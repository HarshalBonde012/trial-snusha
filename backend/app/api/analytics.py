import json
from typing import Optional

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.config import FORECAST_HORIZONS, LIQUIDATION_TIERS, settings
from app.db.database import get_db
from app.db.models import LiquidationApproval, PaymentStatus, ProductOverride, SupplierProfile
from app.schemas.models import (
    LiquidationApprovalRequest,
    PaymentStatusUpdateRequest,
    ProductUpdateRequest,
    SupplierUpdateRequest,
)
from app.services.ai_service import generate_executive_summary
from app.services.data_store import records_clean, store

router = APIRouter(tags=["Analytics"])


@router.get("/dashboard")
def get_dashboard(db: Session = Depends(get_db)):
    sales = store.sales()
    stock = store.stock()
    sup = store.suppliers(db)
    transfers = store.transfers()
    orders = store.supplier_orders()
    liq = store.liquidation(db)
    manifests = store.manifests()
    exec_sum = generate_executive_summary(db)

    monthly_trend = []
    store_split = []
    category_split = []
    if not sales.empty:
        sm = sales[~sales["is_charge"]].copy()
        sm["month"] = sm["date"].dt.to_period("M").astype(str)
        mt = sm.groupby("month", as_index=False).agg(
            revenue=("revenue", "sum"),
            units=("qty", "sum"),
            gross_profit=("gross_profit", "sum"),
        ).sort_values("month").tail(18)
        monthly_trend = records_clean(mt.round(2))

        ss = sm.groupby("store", as_index=False).agg(
            revenue=("revenue", "sum"),
            units=("qty", "sum"),
            avg_margin=("gross_margin_pct", "mean"),
        ).round(2)
        store_split = records_clean(ss)

        cs = sm.groupby("category", as_index=False).agg(
            revenue=("revenue", "sum"),
            units=("qty", "sum"),
        ).sort_values("revenue", ascending=False).head(8).round(2)
        category_split = records_clean(cs)

    liquidation_buckets = []
    if not liq.empty:
        lb = liq.groupby(["age_bucket", "target_margin_pct"], as_index=False).agg(
            items=("product", "count"),
            units=("stock_on_hand", "sum"),
            stock_value=("stock_value", "sum"),
        ).round(2)
        liquidation_buckets = records_clean(lb)

    return {
        "executive_summary": exec_sum["summary_text"],
        "kpis": {
            "total_revenue": round(float(sales[~sales["is_charge"]]["revenue"].sum()), 2) if not sales.empty else 0.0,
            "total_units_sold": int(sales[~sales["is_charge"]]["qty"].sum()) if not sales.empty else 0,
            "avg_margin_pct": round(float(sales[~sales["is_charge"]]["gross_margin_pct"].mean()), 2) if not sales.empty else 0.0,
            "stock_units": int(stock["stock_on_hand"].sum()) if not stock.empty else 0,
            "stock_value": round(float(stock["stock_value"].sum()), 2) if not stock.empty else 0.0,
            "forecast_30d_units": manifests.get("d4", {}).get("horizon_totals", {}).get("30d", {}).get("units", 0),
            "forecast_30d_revenue": manifests.get("d4", {}).get("horizon_totals", {}).get("30d", {}).get("revenue", 0),
            "transfers_count": int(len(transfers)),
            "orders_count": int(len(orders)),
            "suppliers_continue": int((sup["recommendation"] == "Continue").sum()) if not sup.empty else 0,
            "suppliers_review": int((sup["recommendation"] == "Review").sum()) if not sup.empty else 0,
            "suppliers_stop": int((sup["recommendation"] == "Stop").sum()) if not sup.empty else 0,
            "aged_over_12m": int((liq["stock_age_months"] > 12).sum()) if not liq.empty else 0,
        },
        "monthly_trend": monthly_trend,
        "store_split": store_split,
        "category_split": category_split,
        "liquidation_buckets": liquidation_buckets,
        "model_metrics": manifests.get("d4", {}),
        "pipeline_ready": bool(manifests.get("d4")),
    }


@router.get("/sales")
def get_sales(
    store_filter: Optional[str] = Query(default=None, alias="store"),
    category: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = Query(default=150, le=1000),
):
    df = store.sales()
    if df.empty:
        return {"total_rows": 0, "rows": [], "stores": [], "categories": []}
    stores_list = sorted(df["store"].dropna().unique().tolist())
    cats_list = sorted(df["category"].dropna().unique().tolist())
    if store_filter:
        df = df[df["store"] == store_filter]
    if category:
        df = df[df["category"] == category]
    if search:
        s = search.strip()
        df = df[
            df["product"].astype(str).str.contains(s, case=False, na=False)
            | df["supplier"].astype(str).str.contains(s, case=False, na=False)
            | df["bill_no"].astype(str).str.contains(s, case=False, na=False)
        ]
    df = df.sort_values("date", ascending=False)
    summary = {
        "total_revenue": round(float(df["revenue"].sum()), 2),
        "total_qty": int(df["qty"].sum()),
        "avg_margin_pct": round(float(df["gross_margin_pct"].mean()), 2) if len(df) else 0.0,
    }
    return {
        "total_rows": int(len(df)),
        "summary": summary,
        "stores": stores_list,
        "categories": cats_list,
        "rows": records_clean(df.head(limit)),
    }


@router.get("/inward")
def get_inward(
    store_filter: Optional[str] = Query(default=None, alias="store"),
    only_transfers: bool = False,
    only_charges: bool = False,
    search: Optional[str] = None,
    limit: int = Query(default=150, le=1000),
):
    df = store.inward()
    if df.empty:
        return {"total_rows": 0, "rows": [], "transfer_count": 0, "charge_count": 0}
    transfer_count = int(df["is_transfer"].sum())
    charge_count = int(df["is_charge"].sum())
    if store_filter:
        df = df[df["store"] == store_filter]
    if only_transfers:
        df = df[df["is_transfer"]]
    if only_charges:
        df = df[df["is_charge"]]
    if search:
        s = search.strip()
        df = df[
            df["product"].astype(str).str.contains(s, case=False, na=False)
            | df["supplier"].astype(str).str.contains(s, case=False, na=False)
            | df["inward_no"].astype(str).str.contains(s, case=False, na=False)
        ]
    df = df.sort_values("inward_date", ascending=False)
    return {
        "total_rows": int(len(df)),
        "transfer_count": transfer_count,
        "charge_count": charge_count,
        "rows": records_clean(df.head(limit)),
    }


@router.get("/stock")
def get_stock(
    store_filter: Optional[str] = Query(default=None, alias="store"),
    category: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = Query(default=200, le=1000),
):
    df = store.stock()
    if df.empty:
        return {"total_rows": 0, "rows": [], "by_store": [], "stores": [], "categories": []}
    stores_list = sorted(df["store"].dropna().unique().tolist())
    cats_list = sorted(df["category"].dropna().unique().tolist())
    by_store = records_clean(
        df.groupby("store", as_index=False).agg(
            units=("stock_on_hand", "sum"),
            stock_value=("stock_value", "sum"),
            potential_revenue=("potential_revenue", "sum"),
            skus=("product", "nunique"),
        ).round(2)
    )
    if store_filter:
        df = df[df["store"] == store_filter]
    if category:
        df = df[df["category"] == category]
    if search:
        s = search.strip()
        df = df[
            df["product"].astype(str).str.contains(s, case=False, na=False)
            | df["supplier"].astype(str).str.contains(s, case=False, na=False)
        ]
    df = df.sort_values("stock_value", ascending=False)
    return {
        "total_rows": int(len(df)),
        "total_units": int(df["stock_on_hand"].sum()),
        "total_value": round(float(df["stock_value"].sum()), 2),
        "by_store": by_store,
        "stores": stores_list,
        "categories": cats_list,
        "rows": records_clean(df.head(limit)),
    }


@router.get("/products")
def get_products(
    category: Optional[str] = None,
    search: Optional[str] = None,
    shopper_mode: bool = False,
    limit: int = Query(default=120, le=500),
    db: Session = Depends(get_db),
):
    df = store.products(db)
    if df.empty:
        return {"total_rows": 0, "rows": [], "categories": []}
    cats = sorted(df["category"].dropna().unique().tolist())
    if category:
        df = df[df["category"] == category]
    if search:
        s = search.strip()
        df = df[
            df["product"].astype(str).str.contains(s, case=False, na=False)
            | df["supplier"].astype(str).str.contains(s, case=False, na=False)
            | df["supplier_city"].astype(str).str.contains(s, case=False, na=False)
            | df["theme"].astype(str).str.contains(s, case=False, na=False)
        ]
    df = df.sort_values("total_revenue", ascending=False)
    rows = records_clean(df.head(limit))
    if shopper_mode:
        for r in rows:
            for hidden in ("unit_cost", "gross_margin_pct", "supplier", "supplier_city"):
                r.pop(hidden, None)
    return {"total_rows": int(len(df)), "categories": cats, "rows": rows}


@router.patch("/products/{product_name:path}")
def update_product(product_name: str, payload: ProductUpdateRequest, db: Session = Depends(get_db)):
    key = product_name.strip().upper()
    ov = db.query(ProductOverride).filter(ProductOverride.product_key == key).first()
    if not ov:
        ov = ProductOverride(product_key=key, product_name=product_name.strip())
        db.add(ov)
    if payload.picture_link is not None:
        ov.picture_link = payload.picture_link.strip()
    if payload.category is not None:
        ov.category = payload.category.strip().upper()
    if payload.sub_category is not None:
        ov.sub_category = payload.sub_category.strip().upper()
    if payload.color is not None:
        ov.color = payload.color.strip().title()
    if payload.theme is not None:
        ov.theme = payload.theme.strip().title()
    db.commit()
    return {"status": "updated", "product": key}


@router.get("/suppliers")
def get_suppliers(
    recommendation: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = Query(default=200, le=1000),
    db: Session = Depends(get_db),
):
    df = store.suppliers(db)
    if df.empty:
        return {"total_rows": 0, "summary": {}, "rows": []}
    summary = {
        "total": int(len(df)),
        "continue_count": int((df["recommendation"] == "Continue").sum()),
        "review_count": int((df["recommendation"] == "Review").sum()),
        "stop_count": int((df["recommendation"] == "Stop").sum()),
        "avg_score": round(float(df["supplier_score"].mean()), 1),
    }
    if recommendation:
        df = df[df["recommendation"].str.lower() == recommendation.lower()]
    if search:
        s = search.strip()
        df = df[
            df["supplier"].astype(str).str.contains(s, case=False, na=False)
            | df["city"].astype(str).str.contains(s, case=False, na=False)
        ]
    return {"total_rows": int(len(df)), "summary": summary, "rows": records_clean(df.head(limit))}


@router.patch("/suppliers/{supplier_name:path}")
def update_supplier(supplier_name: str, payload: SupplierUpdateRequest, db: Session = Depends(get_db)):
    key = supplier_name.strip().upper()
    prof = db.query(SupplierProfile).filter(SupplierProfile.supplier_key == key).first()
    if not prof:
        prof = SupplierProfile(supplier_key=key, supplier_name=supplier_name.strip())
        db.add(prof)
    if payload.city is not None:
        prof.city = payload.city.strip()
    if payload.credit_days is not None:
        prof.credit_days = int(payload.credit_days)
    if payload.lead_time_days is not None:
        prof.lead_time_days = int(payload.lead_time_days)
    if payload.on_time_delivery_pct is not None:
        prof.on_time_delivery_pct = float(payload.on_time_delivery_pct)
    if payload.notes is not None:
        prof.notes = payload.notes
    db.commit()
    return {"status": "updated", "supplier": key}


@router.get("/payments")
def get_payments(
    status: Optional[str] = None,
    due_bucket: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = Query(default=200, le=1000),
    db: Session = Depends(get_db),
):
    df = store.payments(db)
    if df.empty:
        return {"total_rows": 0, "summary": {}, "rows": []}
    summary = {
        "total_bills": int(len(df)),
        "total_amount": round(float(df["amount_due"].sum()), 2),
        "overdue_amount": round(float(df[df["due_bucket"] == "Overdue (Est.)"]["amount_due"].sum()), 2),
        "due_30_amount": round(float(df[df["due_bucket"] == "Due ≤ 30 days"]["amount_due"].sum()), 2),
        "paid_count": int((df["payment_status"] == "Paid").sum()),
        "unpaid_count": int((df["payment_status"] == "Unpaid").sum()),
        "unknown_count": int((df["payment_status"] == "Unknown").sum()),
    }
    if status:
        df = df[df["payment_status"].str.lower() == status.lower()]
    if due_bucket:
        df = df[df["due_bucket"] == due_bucket]
    if search:
        s = search.strip()
        df = df[
            df["supplier"].astype(str).str.contains(s, case=False, na=False)
            | df["inward_no"].astype(str).str.contains(s, case=False, na=False)
        ]
    return {"total_rows": int(len(df)), "summary": summary, "rows": records_clean(df.head(limit))}


@router.post("/payments/status")
def update_payment_status(payload: PaymentStatusUpdateRequest, db: Session = Depends(get_db)):
    if payload.status not in ("Paid", "Unpaid", "Unknown"):
        raise HTTPException(status_code=400, detail="Status must be Paid, Unpaid, or Unknown")
    row = db.query(PaymentStatus).filter(PaymentStatus.inward_no == payload.inward_no).first()
    if not row:
        row = PaymentStatus(inward_no=payload.inward_no, supplier_name=payload.supplier_name)
        db.add(row)
    row.status = payload.status
    row.paid_date = payload.paid_date
    row.notes = payload.notes or ""
    db.commit()
    return {"status": "updated", "inward_no": row.inward_no, "payment_status": row.status}


@router.get("/forecast")
def get_forecast(
    horizon: str = Query(default="30d"),
    group_by: str = Query(default="category"),
    store_filter: Optional[str] = Query(default=None, alias="store"),
):
    if horizon not in FORECAST_HORIZONS:
        raise HTTPException(status_code=400, detail=f"Invalid horizon. Use one of {list(FORECAST_HORIZONS.keys())}")
    allowed_groups = {"category", "sub_category", "color", "theme", "store", "supplier", "product"}
    if group_by not in allowed_groups:
        group_by = "category"

    df = store.forecast_daily()
    manifests = store.manifests()
    if df.empty:
        return {"horizon": horizon, "group_by": group_by, "series": [], "breakdown": [], "metrics": {}}

    meta = FORECAST_HORIZONS[horizon]
    min_d = df["date"].min()
    max_d = min_d + pd.Timedelta(days=meta["days"] - 1)
    h_df = df[(df["date"] >= min_d) & (df["date"] <= max_d)].copy()
    if store_filter:
        h_df = h_df[h_df["store"] == store_filter]

    # Step aggregation: daily | weekly | monthly
    if meta["step"] == "daily":
        h_df["period"] = h_df["date"].dt.strftime("%Y-%m-%d")
    elif meta["step"] == "weekly":
        h_df["period"] = h_df["date"].dt.to_period("W").apply(lambda p: str(p.start_time.date()))
    else:
        h_df["period"] = h_df["date"].dt.to_period("M").astype(str)

    series = records_clean(
        h_df.groupby("period", as_index=False).agg(
            forecast_units=("forecast_qty", "sum"),
            forecast_revenue=("forecast_revenue", "sum"),
        ).sort_values("period").round(2)
    )
    breakdown = records_clean(
        h_df.groupby(group_by, as_index=False).agg(
            forecast_units=("forecast_qty", "sum"),
            forecast_revenue=("forecast_revenue", "sum"),
        ).sort_values("forecast_revenue", ascending=False).head(25).round(2)
    )

    return {
        "horizon": horizon,
        "horizon_meta": meta,
        "group_by": group_by,
        "total_units": round(float(h_df["forecast_qty"].sum()), 1),
        "total_revenue": round(float(h_df["forecast_revenue"].sum()), 2),
        "series": series,
        "breakdown": breakdown,
        "metrics": manifests.get("d4", {}),
    }


@router.get("/actions/transfers")
def get_transfers(limit: int = Query(default=200, le=500)):
    df = store.transfers()
    return {
        "total_rows": int(len(df)),
        "total_units": int(df["recommended_qty"].sum()) if not df.empty else 0,
        "total_expected_gain": round(float(df["expected_net_gain"].sum()), 2) if not df.empty else 0.0,
        "rows": records_clean(df.head(limit)),
    }


@router.get("/actions/orders")
def get_orders(limit: int = Query(default=200, le=500)):
    df = store.supplier_orders()
    return {
        "total_rows": int(len(df)),
        "total_units": int(df["recommended_order_qty"].sum()) if not df.empty else 0,
        "total_estimated_cost": round(float(df["estimated_order_cost"].sum()), 2) if not df.empty else 0.0,
        "rows": records_clean(df.head(limit)),
    }


@router.get("/actions/liquidation")
def get_liquidation(
    age_bucket: Optional[str] = None,
    only_approval_required: bool = False,
    limit: int = Query(default=200, le=1000),
    db: Session = Depends(get_db),
):
    df = store.liquidation(db)
    tier_schedule = [
        {"age_bucket": t[2], "target_margin_pct": t[3], "action": t[4], "requires_approval": t[5]}
        for t in LIQUIDATION_TIERS
    ]
    if df.empty:
        return {"total_rows": 0, "tiers": tier_schedule, "rows": []}
    if age_bucket:
        df = df[df["age_bucket"] == age_bucket]
    if only_approval_required:
        df = df[df["requires_approval"] == True]  # noqa: E712
    return {
        "total_rows": int(len(df)),
        "total_stock_value": round(float(df["stock_value"].sum()), 2),
        "total_liquidation_value": round(float(df["liquidation_value_at_target"].sum()), 2),
        "approval_required_count": int(df["requires_approval"].sum()),
        "tiers": tier_schedule,
        "rows": records_clean(df.head(limit)),
    }


@router.post("/actions/liquidation/approve")
def approve_liquidation(payload: LiquidationApprovalRequest, db: Session = Depends(get_db)):
    key = f"{payload.store}::{payload.product}"
    row = db.query(LiquidationApproval).filter(LiquidationApproval.approval_key == key).first()
    if not row:
        row = LiquidationApproval(
            approval_key=key,
            store=payload.store,
            product=payload.product,
            proposed_margin_pct=payload.proposed_margin_pct,
            proposed_price=payload.proposed_price,
            approved_by=payload.approved_by,
        )
        db.add(row)
    row.status = payload.status
    row.proposed_margin_pct = payload.proposed_margin_pct
    row.proposed_price = payload.proposed_price
    row.approved_by = payload.approved_by
    row.notes = payload.notes or ""
    db.commit()
    return {"status": row.status, "approval_key": key, "approved_by": row.approved_by}
