import json
import math
import pickle
from typing import Dict, List

import numpy as np
import pandas as pd

try:
    import lightgbm as lgb
    _HAS_LIGHTGBM = True
except Exception:
    lgb = None
    _HAS_LIGHTGBM = False

try:
    from sklearn.ensemble import HistGradientBoostingRegressor
    _HAS_SKLEARN = True
except Exception:
    HistGradientBoostingRegressor = None
    _HAS_SKLEARN = False

from app.core.config import settings


class NumpySeasonalRidgeModel:
    """Zero-DLL regularized linear model over lags, rolling means & calendar features."""

    def __init__(self, alpha: float = 1.0):
        self.alpha = alpha
        self.coef_: np.ndarray | None = None
        self.intercept_: float = 0.0

    def fit(self, X, y):
        Xa = np.asarray(X, dtype=float)
        ya = np.asarray(y, dtype=float)
        n, p = Xa.shape
        X_mean = Xa.mean(axis=0)
        y_mean = float(ya.mean())
        Xc = Xa - X_mean
        yc = ya - y_mean
        A = Xc.T @ Xc + self.alpha * np.eye(p)
        b = Xc.T @ yc
        self.coef_ = np.linalg.solve(A, b)
        self.intercept_ = y_mean - float(X_mean @ self.coef_)
        return self

    def predict(self, X):
        Xa = np.asarray(X, dtype=float)
        return np.clip(Xa @ self.coef_ + self.intercept_, 0.0, None)


def _compute_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, float]:
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.clip(np.asarray(y_pred, dtype=float), 0, None)
    mae = float(np.mean(np.abs(y_true - y_pred)))
    rmse = float(np.sqrt(np.mean((y_true - y_pred) ** 2)))
    denom = float(np.sum(np.abs(y_true)))
    wape = float(np.sum(np.abs(y_true - y_pred)) / denom * 100.0) if denom > 0 else 0.0
    return {"mae": round(mae, 4), "rmse": round(rmse, 4), "wape_pct": round(wape, 2)}


def run_d4() -> Dict[str, dict]:
    """ML feature engineering (D4), LightGBM training vs seasonal baseline, forecasts & action recommendations."""
    d2_dir = settings.processed_data_path / "d2_cleaned"
    d3_dir = settings.processed_data_path / "d3_analytics"
    d4_dir = settings.processed_data_path / "d4_ml_ready"
    models_dir = settings.models_path
    d4_dir.mkdir(parents=True, exist_ok=True)
    models_dir.mkdir(parents=True, exist_ok=True)

    sales = pd.read_parquet(d2_dir / "sales.parquet") if (d2_dir / "sales.parquet").exists() else pd.DataFrame()
    stock = pd.read_parquet(d3_dir / "stock_valuation.parquet") if (d3_dir / "stock_valuation.parquet").exists() else pd.DataFrame()
    scorecard = pd.read_parquet(d3_dir / "supplier_scorecard.parquet") if (d3_dir / "supplier_scorecard.parquet").exists() else pd.DataFrame()
    products = pd.read_parquet(d2_dir / "products_master.parquet") if (d2_dir / "products_master.parquet").exists() else pd.DataFrame()

    if sales.empty:
        return {"status": "skipped", "reason": "No sales data"}

    sales_merch = sales[~sales["is_charge"]].copy()
    max_date = sales_merch["date"].max()
    min_date = max_date - pd.Timedelta(days=364)  # Use recent 1 year for fast dense daily panel

    # Aggregate daily sales at store x product level
    daily = (
        sales_merch.groupby(["store", "product", "date"])
        .agg(qty=("qty", "sum"), revenue=("revenue", "sum"), avg_price=("effective_selling_price", "mean"))
        .reset_index()
    )

    # Keep active store x product pairs (sold at least once in last 365 days)
    recent_pairs = daily[daily["date"] >= min_date][["store", "product"]].drop_duplicates()
    if recent_pairs.empty:
        recent_pairs = daily[["store", "product"]].drop_duplicates()

    all_dates = pd.date_range(start=min_date, end=max_date, freq="D")
    panel = (
        recent_pairs.assign(_key=1)
        .merge(pd.DataFrame({"date": all_dates, "_key": 1}), on="_key")
        .drop(columns=["_key"])
        .merge(daily[["store", "product", "date", "qty", "avg_price"]], on=["store", "product", "date"], how="left")
    )
    panel["qty"] = panel["qty"].fillna(0.0)
    panel["avg_price"] = panel.groupby(["store", "product"])["avg_price"].ffill().bfill().fillna(0.0)

    # Encode categorical IDs
    store_categories = sorted(panel["store"].unique().tolist())
    product_categories = sorted(panel["product"].unique().tolist())
    store_to_id = {s: i for i, s in enumerate(store_categories)}
    prod_to_id = {p: i for i, p in enumerate(product_categories)}
    panel["store_id"] = panel["store"].map(store_to_id)
    panel["product_id"] = panel["product"].map(prod_to_id)

    panel = panel.sort_values(["store", "product", "date"]).reset_index(drop=True)
    grp = panel.groupby(["store", "product"])["qty"]
    panel["lag_1"] = grp.shift(1).fillna(0.0)
    panel["lag_7"] = grp.shift(7).fillna(0.0)
    panel["lag_14"] = grp.shift(14).fillna(0.0)
    panel["lag_28"] = grp.shift(28).fillna(0.0)
    panel["roll_mean_7"] = grp.transform(lambda x: x.shift(1).rolling(7, min_periods=1).mean()).fillna(0.0)
    panel["roll_mean_28"] = grp.transform(lambda x: x.shift(1).rolling(28, min_periods=1).mean()).fillna(0.0)
    panel["day_of_week"] = panel["date"].dt.dayofweek
    panel["month"] = panel["date"].dt.month
    panel["day_of_month"] = panel["date"].dt.day
    panel["is_weekend"] = (panel["day_of_week"] >= 5).astype(int)

    # Save D4 ML features Parquet
    panel.to_parquet(d4_dir / "ml_features.parquet", index=False)

    feature_cols = [
        "store_id", "product_id", "day_of_week", "month", "day_of_month",
        "is_weekend", "lag_1", "lag_7", "lag_14", "lag_28",
        "roll_mean_7", "roll_mean_28", "avg_price",
    ]

    # Chronological holdout: last 28 days for testing (later dates)
    cutoff_date = max_date - pd.Timedelta(days=27)
    train_df = panel[panel["date"] < cutoff_date].copy()
    test_df = panel[panel["date"] >= cutoff_date].copy()

    # Seasonal baseline prediction (average of lag_7 and roll_mean_28)
    baseline_pred = 0.5 * test_df["lag_7"].values + 0.5 * test_df["roll_mean_28"].values
    baseline_metrics = _compute_metrics(test_df["qty"].values, baseline_pred)

    # Train forecasting model: LightGBM -> HistGradientBoosting -> NumpySeasonalRidge
    if _HAS_LIGHTGBM:
        model_type = "LightGBM"
        model = lgb.LGBMRegressor(
            n_estimators=120,
            learning_rate=0.05,
            num_leaves=31,
            subsample_for_bin=50000,
            min_child_samples=20,
            random_state=42,
            verbosity=-1,
        )
    elif _HAS_SKLEARN:
        model_type = "HistGradientBoosting (LightGBM-compat)"
        model = HistGradientBoostingRegressor(
            max_iter=120,
            learning_rate=0.05,
            max_leaf_nodes=31,
            min_samples_leaf=20,
            random_state=42,
        )
    else:
        model_type = "Seasonal Ridge Regression (NumPy)"
        model = NumpySeasonalRidgeModel(alpha=10.0)
    model.fit(train_df[feature_cols], train_df["qty"])
    lgb_pred = np.clip(model.predict(test_df[feature_cols]), 0, None)
    lgb_metrics = _compute_metrics(test_df["qty"].values, lgb_pred)

    # Save versioned model artifact (pickle - loaded strictly from trusted local models/ dir)
    model_artifact = {
        "version": "v1.0.0",
        "model_type": model_type,
        "feature_cols": feature_cols,
        "store_to_id": store_to_id,
        "prod_to_id": prod_to_id,
        "model": model,
        "train_start": str(train_df["date"].min().date()),
        "train_end": str(train_df["date"].max().date()),
        "test_start": str(test_df["date"].min().date()),
        "test_end": str(test_df["date"].max().date()),
        "metrics_lightgbm": lgb_metrics,
        "metrics_baseline": baseline_metrics,
    }
    model_path = models_dir / "forecast_model_v1.pkl"
    with open(model_path, "wb") as f:
        pickle.dump(model_artifact, f)

    meta_only = {k: v for k, v in model_artifact.items() if k != "model"}
    (models_dir / "forecast_model_metadata.json").write_text(json.dumps(meta_only, indent=2), encoding="utf-8")

    # Generate daily forecasts for next 365 days per store x product
    # Fast seasonal-adjusted LightGBM anchor: use model on next 30 days & seasonal monthly index for 31..365
    # Calculate monthly seasonality index from historical sales
    hist_monthly = sales_merch.groupby(sales_merch["date"].dt.month)["qty"].sum()
    avg_monthly = float(hist_monthly.mean()) if not hist_monthly.empty else 1.0
    seasonality = {m: float(hist_monthly.get(m, avg_monthly) / avg_monthly) for m in range(1, 13)}
    # Clip extreme seasonality multipliers for stability
    seasonality = {m: max(0.5, min(1.8, v)) for m, v in seasonality.items()}

    latest_state = (
        panel[panel["date"] == max_date][
            ["store", "product", "store_id", "product_id", "avg_price", "lag_1", "lag_7", "lag_14", "lag_28", "roll_mean_7", "roll_mean_28", "qty"]
        ].copy()
    )
    # Daily run-rate blend (7d/28d) for long-horizon consistency
    latest_state["base_daily_rate"] = (0.35 * latest_state["roll_mean_7"] + 0.65 * latest_state["roll_mean_28"]).clip(lower=0.0)

    # First 30 days predicted with LightGBM
    future_rows: List[pd.DataFrame] = []
    for day_offset in range(1, 366):
        f_date = max_date + pd.Timedelta(days=day_offset)
        step_df = latest_state[["store", "product", "store_id", "product_id", "avg_price", "base_daily_rate", "lag_1", "lag_7", "lag_14", "lag_28", "roll_mean_7", "roll_mean_28"]].copy()
        step_df["date"] = f_date
        step_df["day_of_week"] = f_date.dayofweek
        step_df["month"] = f_date.month
        step_df["day_of_month"] = f_date.day
        step_df["is_weekend"] = int(f_date.dayofweek >= 5)

        if day_offset <= 30:
            raw_pred = np.clip(model.predict(step_df[feature_cols]), 0, None)
            # Blend slightly with base rate to prevent zero-collapse on sparse fashion SKUs
            step_df["forecast_qty"] = np.round(0.65 * raw_pred + 0.35 * step_df["base_daily_rate"].values, 3)
        else:
            s_mult = seasonality.get(f_date.month, 1.0)
            dow_mult = 1.15 if f_date.dayofweek >= 5 else 0.94
            step_df["forecast_qty"] = np.round(step_df["base_daily_rate"].values * s_mult * dow_mult, 3)

        step_df["forecast_revenue"] = np.round(step_df["forecast_qty"] * step_df["avg_price"], 2)
        future_rows.append(step_df[["store", "product", "date", "forecast_qty", "forecast_revenue"]])

    forecast_daily = pd.concat(future_rows, ignore_index=True)

    # Attach product dimensions for consistent rollups (category, sub_category, color, theme, supplier)
    if not products.empty:
        dim_cols = ["product", "category", "sub_category", "color", "theme", "supplier", "supplier_city", "unit_cost", "selling_price"]
        forecast_daily = forecast_daily.merge(products[[c for c in dim_cols if c in products.columns]], on="product", how="left")
    for col in ["category", "sub_category", "color", "theme", "supplier", "supplier_city"]:
        if col in forecast_daily.columns:
            forecast_daily[col] = forecast_daily[col].fillna("UNKNOWN")

    forecast_daily.to_parquet(d4_dir / "forecast_daily.parquet", index=False)

    # Pre-aggregate 4 horizons so dashboard queries are instant
    horizon_stats = {}
    for key, days in [("10d", 10), ("30d", 30), ("90d", 90), ("1y", 365)]:
        h_df = forecast_daily[forecast_daily["date"] <= max_date + pd.Timedelta(days=days)]
        horizon_stats[key] = {
            "units": round(float(h_df["forecast_qty"].sum()), 1),
            "revenue": round(float(h_df["forecast_revenue"].sum()), 2),
        }

    # --- Action Engine 1: Stock Transfers between stores ---
    f30 = (
        forecast_daily[forecast_daily["date"] <= max_date + pd.Timedelta(days=30)]
        .groupby(["store", "product"])["forecast_qty"].sum()
        .reset_index()
        .rename(columns={"forecast_qty": "forecast_30d"})
    )
    f10 = (
        forecast_daily[forecast_daily["date"] <= max_date + pd.Timedelta(days=10)]
        .groupby(["store", "product"])["forecast_qty"].sum()
        .reset_index()
        .rename(columns={"forecast_qty": "forecast_10d"})
    )

    transfer_rows = []
    if not stock.empty:
        st_f = stock.merge(f30, on=["store", "product"], how="left").merge(f10, on=["store", "product"], how="left")
        st_f["forecast_30d"] = st_f["forecast_30d"].fillna(0.0)
        st_f["forecast_10d"] = st_f["forecast_10d"].fillna(0.0)
        st_f["surplus_qty"] = st_f["stock_on_hand"] - (st_f["forecast_30d"] * 1.2)
        st_f["shortage_qty"] = (st_f["forecast_30d"] * 1.1) - st_f["stock_on_hand"]

        for product, grp in st_f.groupby("product"):
            if grp["store"].nunique() < 2:
                continue
            surplus_stores = grp[grp["surplus_qty"] >= 1].sort_values("surplus_qty", ascending=False)
            short_stores = grp[grp["shortage_qty"] >= 1].sort_values("shortage_qty", ascending=False)
            if surplus_stores.empty or short_stores.empty:
                continue
            src = surplus_stores.iloc[0]
            dst = short_stores.iloc[0]
            if src["store"] == dst["store"]:
                continue
            qty = int(math.floor(min(src["surplus_qty"], dst["shortage_qty"])))
            if qty <= 0:
                continue
            unit_margin = max(0.0, float(dst["selling_price"]) - float(dst["unit_cost"]))
            transfer_cost = settings.DEFAULT_TRANSFER_COST_PER_UNIT
            expected_gain = round((unit_margin - transfer_cost) * qty, 2)
            if unit_margin > transfer_cost:
                transfer_rows.append({
                    "product": product,
                    "category": src.get("category", "GENERAL"),
                    "from_store": src["store"],
                    "to_store": dst["store"],
                    "recommended_qty": qty,
                    "from_stock": int(src["stock_on_hand"]),
                    "to_stock": int(dst["stock_on_hand"]),
                    "to_forecast_30d": round(float(dst["forecast_30d"]), 1),
                    "unit_margin": round(unit_margin, 2),
                    "transfer_cost_per_unit": transfer_cost,
                    "expected_net_gain": expected_gain,
                    "priority": "Urgent" if dst["stock_on_hand"] < dst["forecast_10d"] else "Normal",
                })
    transfers_df = pd.DataFrame(transfer_rows)
    if not transfers_df.empty:
        transfers_df = transfers_df.sort_values("expected_net_gain", ascending=False)
    transfers_df.to_parquet(d4_dir / "transfers.parquet", index=False)

    # --- Action Engine 2: Supplier Orders ---
    # Order qty = forecast demand over (lead_time + review_period) + safety_stock - stock_on_hand - stock_on_order
    lead_review_days = settings.DEFAULT_LEAD_TIME_DAYS + settings.DEFAULT_REVIEW_PERIOD_DAYS
    safety_days = settings.SAFETY_STOCK_DAYS
    score_map = dict(zip(scorecard["supplier"], scorecard["supplier_score"])) if not scorecard.empty else {}
    rec_map = dict(zip(scorecard["supplier"], scorecard["recommendation"])) if not scorecard.empty else {}
    city_map = dict(zip(scorecard["supplier"], scorecard["city"])) if not scorecard.empty else {}

    order_rows = []
    if not stock.empty:
        f_lr = (
            forecast_daily[forecast_daily["date"] <= max_date + pd.Timedelta(days=lead_review_days)]
            .groupby(["store", "product"])["forecast_qty"].sum()
            .reset_index()
            .rename(columns={"forecast_qty": "forecast_lead_review"})
        )
        f_s = (
            forecast_daily[forecast_daily["date"] <= max_date + pd.Timedelta(days=safety_days)]
            .groupby(["store", "product"])["forecast_qty"].sum()
            .reset_index()
            .rename(columns={"forecast_qty": "safety_stock"})
        )
        ord_df = stock.merge(f_lr, on=["store", "product"], how="left").merge(f_s, on=["store", "product"], how="left")
        ord_df["forecast_lead_review"] = ord_df["forecast_lead_review"].fillna(0.0)
        ord_df["safety_stock"] = ord_df["safety_stock"].fillna(0.0)
        ord_df["stock_on_order"] = 0.0
        ord_df["raw_order_qty"] = (
            ord_df["forecast_lead_review"] + ord_df["safety_stock"]
            - ord_df["stock_on_hand"] - ord_df["stock_on_order"]
        )
        need = ord_df[ord_df["raw_order_qty"] >= 1].copy()
        for _, r in need.iterrows():
            qty = int(math.ceil(r["raw_order_qty"]))
            sup = r.get("supplier", "UNKNOWN SUPPLIER")
            score = float(score_map.get(sup, 60.0))
            rec = rec_map.get(sup, "Review")
            order_rows.append({
                "store": r["store"],
                "product": r["product"],
                "category": r.get("category", "GENERAL"),
                "supplier": sup,
                "supplier_city": city_map.get(sup, r.get("supplier_city", "Unknown")),
                "supplier_score": round(score, 1),
                "supplier_recommendation": rec,
                "stock_on_hand": int(r["stock_on_hand"]),
                "forecast_demand": round(float(r["forecast_lead_review"]), 1),
                "safety_stock": round(float(r["safety_stock"]), 1),
                "stock_on_order": 0,
                "recommended_order_qty": qty,
                "estimated_order_cost": round(qty * float(r["unit_cost"]), 2),
                "priority": "Urgent" if r["stock_on_hand"] <= r["safety_stock"] else "Standard",
            })
    orders_df = pd.DataFrame(order_rows)
    if not orders_df.empty:
        orders_df = orders_df.sort_values(["priority", "estimated_order_cost"], ascending=[False, False])
    orders_df.to_parquet(d4_dir / "supplier_orders.parquet", index=False)

    summary = {
        "model_version": "v1.0.0",
        "model_type": model_type,
        "forecast_anchor_date": str(max_date.date()),
        "store_product_pairs": int(len(recent_pairs)),
        "train_rows": int(len(train_df)),
        "test_rows": int(len(test_df)),
        "metrics_lightgbm": lgb_metrics,
        "metrics_baseline": baseline_metrics,
        "horizon_totals": horizon_stats,
        "transfer_recommendations": int(len(transfers_df)),
        "order_recommendations": int(len(orders_df)),
    }
    (d4_dir / "d4_manifest.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary
