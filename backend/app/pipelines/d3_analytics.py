import json
from typing import Dict

import numpy as np
import pandas as pd

from app.core.config import settings
from app.pipelines.common import (
    calc_gross_margin_pct,
    get_liquidation_tier,
    suggested_liquidation_price,
)


def run_d3() -> Dict[str, dict]:
    """Feature engineering & EDA: D2 -> D3 Stock, Valuation, Liquidation, Supplier Scorecard, Payments."""
    d2_dir = settings.processed_data_path / "d2_cleaned"
    d3_dir = settings.processed_data_path / "d3_analytics"
    d3_dir.mkdir(parents=True, exist_ok=True)

    sales = pd.read_parquet(d2_dir / "sales.parquet") if (d2_dir / "sales.parquet").exists() else pd.DataFrame()
    inward = pd.read_parquet(d2_dir / "inward.parquet") if (d2_dir / "inward.parquet").exists() else pd.DataFrame()
    products = pd.read_parquet(d2_dir / "products_master.parquet") if (d2_dir / "products_master.parquet").exists() else pd.DataFrame()
    suppliers = pd.read_parquet(d2_dir / "suppliers_master.parquet") if (d2_dir / "suppliers_master.parquet").exists() else pd.DataFrame()
    cust_ret = pd.read_parquet(d2_dir / "customer_returns.parquet") if (d2_dir / "customer_returns.parquet").exists() else pd.DataFrame()
    stock_uploaded = pd.read_parquet(d2_dir / "stock_uploaded.parquet") if (d2_dir / "stock_uploaded.parquet").exists() else pd.DataFrame()

    sales_merch = sales[~sales["is_charge"]].copy() if not sales.empty else pd.DataFrame()
    inward_merch = inward[(~inward["is_charge"]) & (~inward["is_transfer"])].copy() if not inward.empty else pd.DataFrame()

    # Reference date = max observed transaction date so aging reflects the actual dataset
    ref_candidates = []
    if not sales_merch.empty:
        ref_candidates.append(sales_merch["date"].max())
    if not inward_merch.empty:
        ref_candidates.append(inward_merch["inward_date"].max())
    reference_date = max(ref_candidates) if ref_candidates else pd.Timestamp.utcnow().normalize()

    # 1. Stock by Store x Product (uploaded stock OR estimated: inward - sales + returns)
    if not stock_uploaded.empty:
        stock_sp = stock_uploaded.copy()
        stock_sp["inward_qty"] = 0.0
        stock_sp["sold_qty"] = 0.0
        stock_sp["cust_return_qty"] = 0.0
        stock_sp["stock_source"] = "uploaded"
    else:
        iw_grp = (
            inward_merch.groupby(["store", "product"]).agg(
                inward_qty=("qty", "sum"),
                last_inward_date=("inward_date", "max"),
                avg_inward_cost=("unit_cost", "mean"),
                avg_sale_rate=("sale_rate", "mean"),
            ).reset_index()
            if not inward_merch.empty
            else pd.DataFrame(columns=["store", "product", "inward_qty", "last_inward_date", "avg_inward_cost", "avg_sale_rate"])
        )
        s_grp = (
            sales_merch.groupby(["store", "product"]).agg(
                sold_qty=("qty", "sum"),
                last_sale_date=("date", "max"),
                avg_selling_price=("effective_selling_price", "mean"),
                avg_sales_cost=("unit_cost", "mean"),
                revenue=("revenue", "sum"),
            ).reset_index()
            if not sales_merch.empty
            else pd.DataFrame(columns=["store", "product", "sold_qty", "last_sale_date", "avg_selling_price", "avg_sales_cost", "revenue"])
        )
        cr_grp = (
            cust_ret[cust_ret["product"] != "GENERAL RETURN"].groupby(["store", "product"]).agg(
                cust_return_qty=("qty", "sum")
            ).reset_index()
            if not cust_ret.empty
            else pd.DataFrame(columns=["store", "product", "cust_return_qty"])
        )

        stock_sp = iw_grp.merge(s_grp, on=["store", "product"], how="outer").merge(cr_grp, on=["store", "product"], how="outer")
        stock_sp["inward_qty"] = stock_sp["inward_qty"].fillna(0.0)
        stock_sp["sold_qty"] = stock_sp["sold_qty"].fillna(0.0)
        stock_sp["cust_return_qty"] = stock_sp["cust_return_qty"].fillna(0.0)
        stock_sp["revenue"] = stock_sp["revenue"].fillna(0.0)
        stock_sp["net_balance_raw"] = stock_sp["inward_qty"] - stock_sp["sold_qty"] + stock_sp["cust_return_qty"]
        stock_sp["stock_on_hand"] = stock_sp["net_balance_raw"].clip(lower=0.0)
        stock_sp["stock_source"] = "estimated"

    # Enrich stock with product master attributes
    if not products.empty:
        p_meta = products[["product", "category", "sub_category", "color", "theme", "supplier", "supplier_city", "picture_link", "unit_cost", "selling_price", "first_inward_date", "last_inward_date"]].rename(
            columns={"unit_cost": "pm_unit_cost", "selling_price": "pm_selling_price", "last_inward_date": "pm_last_inward_date"}
        )
        stock_sp = stock_sp.merge(p_meta, on="product", how="left")
    else:
        for col in ["category", "sub_category", "color", "theme", "supplier", "supplier_city", "picture_link"]:
            stock_sp[col] = "Unknown"
        stock_sp["pm_unit_cost"] = 0.0
        stock_sp["pm_selling_price"] = 0.0
        stock_sp["pm_last_inward_date"] = reference_date

    stock_sp["unit_cost"] = np.where(
        stock_sp.get("avg_inward_cost", pd.Series(0.0, index=stock_sp.index)).fillna(0) > 0,
        stock_sp.get("avg_inward_cost", pd.Series(0.0, index=stock_sp.index)).fillna(0),
        np.where(
            stock_sp.get("avg_sales_cost", pd.Series(0.0, index=stock_sp.index)).fillna(0) > 0,
            stock_sp.get("avg_sales_cost", pd.Series(0.0, index=stock_sp.index)).fillna(0),
            stock_sp["pm_unit_cost"].fillna(0),
        ),
    )
    stock_sp["selling_price"] = np.where(
        stock_sp.get("avg_selling_price", pd.Series(0.0, index=stock_sp.index)).fillna(0) > 0,
        stock_sp.get("avg_selling_price", pd.Series(0.0, index=stock_sp.index)).fillna(0),
        stock_sp["pm_selling_price"].fillna(0),
    )
    stock_sp["stock_value"] = (stock_sp["stock_on_hand"] * stock_sp["unit_cost"]).round(2)
    stock_sp["potential_revenue"] = (stock_sp["stock_on_hand"] * stock_sp["selling_price"]).round(2)
    stock_sp["gross_margin_pct"] = [
        calc_gross_margin_pct(sp, uc)
        for sp, uc in zip(stock_sp["selling_price"], stock_sp["unit_cost"])
    ]

    # Stock age calculation relative to reference_date
    age_date = stock_sp.get("last_inward_date", pd.Series(pd.NaT, index=stock_sp.index))
    if "pm_last_inward_date" in stock_sp.columns:
        age_date = age_date.fillna(stock_sp["pm_last_inward_date"])
    if "last_sale_date" in stock_sp.columns:
        age_date = age_date.fillna(stock_sp["last_sale_date"])
    age_date = pd.to_datetime(age_date, errors="coerce").fillna(reference_date)

    stock_sp["stock_age_days"] = (reference_date - age_date).dt.days.clip(lower=0)
    stock_sp["stock_age_months"] = (stock_sp["stock_age_days"] / 30.44).round(1)

    # Apply Liquidation & Margin Reduction Schedule (PDF Page 4)
    tiers = [get_liquidation_tier(m) for m in stock_sp["stock_age_months"]]
    stock_sp["age_bucket"] = [t[0] for t in tiers]
    stock_sp["target_margin_pct"] = [t[1] for t in tiers]
    stock_sp["liquidation_action"] = [t[2] for t in tiers]
    stock_sp["requires_approval"] = [t[3] for t in tiers]
    stock_sp["suggested_liquidation_price"] = [
        suggested_liquidation_price(uc, tm)
        for uc, tm in zip(stock_sp["unit_cost"], stock_sp["target_margin_pct"])
    ]
    stock_sp["liquidation_value_at_target"] = (
        stock_sp["stock_on_hand"] * stock_sp["suggested_liquidation_price"]
    ).round(2)

    stock_sp.to_parquet(d3_dir / "stock_valuation.parquet", index=False)

    # 2. Liquidation Summary Table (items with stock on hand > 0)
    liq = stock_sp[stock_sp["stock_on_hand"] > 0].copy()
    liq = liq.sort_values(["stock_age_months", "stock_value"], ascending=[False, False])
    liq.to_parquet(d3_dir / "liquidation.parquet", index=False)

    # 3. Supplier Scorecard
    # Weights: on-time delivery 30% + quality 30% + sell-through 25% + margin 15%
    if not suppliers.empty:
        sc = suppliers.copy()
        sc["return_rate_pct"] = np.where(
            sc["total_inward_qty"] > 0,
            (sc["total_return_qty"] / sc["total_inward_qty"] * 100.0).clip(0, 100),
            0.0,
        ).round(2)
        sc["sell_through_pct"] = np.where(
            sc["total_inward_qty"] > 0,
            (sc["total_sold_qty"] / sc["total_inward_qty"] * 100.0).clip(0, 100),
            np.where(sc["total_sold_qty"] > 0, 70.0, 0.0),
        ).round(2)
        sc["on_time_score"] = 85.0  # Default baseline until manually edited in SupplierProfile
        sc["quality_score"] = (100.0 - sc["return_rate_pct"] * 2.5).clip(20, 100).round(2)
        sc["sell_through_score"] = sc["sell_through_pct"].clip(0, 100).round(2)
        sc["margin_score"] = (sc["avg_margin_pct"].clip(0, 100) / settings.BASELINE_MARGIN_PCT * 100.0).clip(0, 100).round(2)
        sc["supplier_score"] = (
            sc["on_time_score"] * settings.SUPPLIER_WEIGHT_ON_TIME
            + sc["quality_score"] * settings.SUPPLIER_WEIGHT_QUALITY
            + sc["sell_through_score"] * settings.SUPPLIER_WEIGHT_SELL_THROUGH
            + sc["margin_score"] * settings.SUPPLIER_WEIGHT_MARGIN
        ).round(2)
        sc["recommendation"] = np.where(
            sc["supplier_score"] >= 70,
            "Continue",
            np.where(sc["supplier_score"] >= 50, "Review", "Stop"),
        )
        total_pos_score = sc["supplier_score"].sum()
        sc["order_share_pct"] = (
            (sc["supplier_score"] / total_pos_score * 100.0).round(3)
            if total_pos_score > 0
            else 0.0
        )
        sc = sc.sort_values("supplier_score", ascending=False)
        sc.to_parquet(d3_dir / "supplier_scorecard.parquet", index=False)
    else:
        sc = pd.DataFrame()

    # 4. Supplier Payment Schedules (estimated due date = inward date + credit days)
    if not inward_merch.empty:
        credit_lookup = dict(zip(sc["supplier"], sc["credit_days"])) if not sc.empty else {}
        score_lookup = dict(zip(sc["supplier"], sc["supplier_score"])) if not sc.empty else {}
        rec_lookup = dict(zip(sc["supplier"], sc["recommendation"])) if not sc.empty else {}

        pay = inward_merch.groupby(["inward_no", "store", "supplier", "supplier_city", "inward_date"]).agg(
            total_qty=("qty", "sum"),
            amount_due=("total_cost", "sum"),
        ).reset_index()
        pay["credit_days"] = pay["supplier"].map(lambda s: int(credit_lookup.get(s, settings.DEFAULT_CREDIT_DAYS)))
        pay["estimated_due_date"] = pay["inward_date"] + pd.to_timedelta(pay["credit_days"], unit="D")
        pay["supplier_score"] = pay["supplier"].map(lambda s: float(score_lookup.get(s, 60.0)))
        pay["supplier_recommendation"] = pay["supplier"].map(lambda s: rec_lookup.get(s, "Review"))
        pay["payment_status"] = "Unknown"  # Paid/Unpaid is manual unless marked by user
        pay["days_until_due"] = (pay["estimated_due_date"] - reference_date).dt.days
        pay["due_bucket"] = np.where(
            pay["days_until_due"] < 0,
            "Overdue (Est.)",
            np.where(pay["days_until_due"] <= 30, "Due ≤ 30 days", "Due > 30 days"),
        )
        pay = pay.sort_values("estimated_due_date", ascending=False)
        pay.to_parquet(d3_dir / "payment_schedules.parquet", index=False)
    else:
        pay = pd.DataFrame()

    summary = {
        "reference_date": str(reference_date.date()),
        "stock_rows": int(len(stock_sp)),
        "total_stock_units": round(float(stock_sp["stock_on_hand"].sum()), 2) if not stock_sp.empty else 0.0,
        "total_stock_value": round(float(stock_sp["stock_value"].sum()), 2) if not stock_sp.empty else 0.0,
        "liquidation_items": int(len(liq)),
        "aged_above_12m_items": int((liq["stock_age_months"] > 12).sum()) if not liq.empty else 0,
        "suppliers_scored": int(len(sc)),
        "suppliers_continue": int((sc["recommendation"] == "Continue").sum()) if not sc.empty else 0,
        "suppliers_review": int((sc["recommendation"] == "Review").sum()) if not sc.empty else 0,
        "suppliers_stop": int((sc["recommendation"] == "Stop").sum()) if not sc.empty else 0,
        "payment_schedules": int(len(pay)),
    }
    (d3_dir / "d3_manifest.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary
