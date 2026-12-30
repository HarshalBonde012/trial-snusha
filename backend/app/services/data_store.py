import json
from typing import Any, Dict, List

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import LiquidationApproval, PaymentStatus, ProductOverride, SupplierProfile


def _load_parquet(rel_path: str) -> pd.DataFrame:
    full = settings.processed_data_path / rel_path
    if not full.exists():
        return pd.DataFrame()
    return pd.read_parquet(full)


def _load_json(rel_path: str) -> Dict[str, Any]:
    full = settings.processed_data_path / rel_path
    if not full.exists():
        return {}
    return json.loads(full.read_text(encoding="utf-8"))


def records_clean(df: pd.DataFrame) -> List[Dict[str, Any]]:
    """Convert DataFrame to JSON-safe records (dates -> ISO strings, NaN -> None)."""
    if df is None or df.empty:
        return []
    out = df.copy()
    for col in out.columns:
        if pd.api.types.is_datetime64_any_dtype(out[col]):
            out[col] = out[col].dt.strftime("%Y-%m-%d").where(out[col].notna(), None)
        elif out[col].dtype == "object" or str(out[col].dtype) == "string":
            out[col] = out[col].where(out[col].notna(), None)
    records = out.replace({np.nan: None, np.inf: None, -np.inf: None}).to_dict(orient="records")
    return records


class DataStore:
    def manifests(self) -> Dict[str, Any]:
        return {
            "d1": _load_json("d1_schema_mapped/d1_manifest.json"),
            "d2": _load_json("d2_cleaned/d2_manifest.json"),
            "d3": _load_json("d3_analytics/d3_manifest.json"),
            "d4": _load_json("d4_ml_ready/d4_manifest.json"),
        }

    def sales(self) -> pd.DataFrame:
        return _load_parquet("d2_cleaned/sales.parquet")

    def inward(self) -> pd.DataFrame:
        return _load_parquet("d2_cleaned/inward.parquet")

    def supplier_returns(self) -> pd.DataFrame:
        return _load_parquet("d2_cleaned/supplier_returns.parquet")

    def customer_returns(self) -> pd.DataFrame:
        return _load_parquet("d2_cleaned/customer_returns.parquet")

    def stock(self) -> pd.DataFrame:
        return _load_parquet("d3_analytics/stock_valuation.parquet")

    def forecast_daily(self) -> pd.DataFrame:
        return _load_parquet("d4_ml_ready/forecast_daily.parquet")

    def transfers(self) -> pd.DataFrame:
        return _load_parquet("d4_ml_ready/transfers.parquet")

    def supplier_orders(self) -> pd.DataFrame:
        return _load_parquet("d4_ml_ready/supplier_orders.parquet")

    def products(self, db: Session | None = None) -> pd.DataFrame:
        df = _load_parquet("d2_cleaned/products_master.parquet")
        if df.empty or db is None:
            return df
        overrides = {
            o.product_key: o
            for o in db.query(ProductOverride).all()
        }
        if not overrides:
            return df
        df = df.copy()
        for idx, row in df.iterrows():
            ov = overrides.get(str(row["product"]).upper())
            if ov:
                if ov.picture_link is not None:
                    df.at[idx, "picture_link"] = ov.picture_link
                if ov.category:
                    df.at[idx, "category"] = ov.category
                if ov.sub_category:
                    df.at[idx, "sub_category"] = ov.sub_category
                if ov.color:
                    df.at[idx, "color"] = ov.color
                if ov.theme:
                    df.at[idx, "theme"] = ov.theme
        return df

    def suppliers(self, db: Session | None = None) -> pd.DataFrame:
        df = _load_parquet("d3_analytics/supplier_scorecard.parquet")
        if df.empty or db is None:
            return df
        profiles = {p.supplier_key: p for p in db.query(SupplierProfile).all()}
        if not profiles:
            return df
        df = df.copy()
        for idx, row in df.iterrows():
            prof = profiles.get(str(row["supplier"]).upper())
            if prof:
                if prof.city:
                    df.at[idx, "city"] = prof.city
                df.at[idx, "credit_days"] = int(prof.credit_days)
                df.at[idx, "lead_time_days"] = int(prof.lead_time_days)
                df.at[idx, "on_time_score"] = float(prof.on_time_delivery_pct)
                # Recompute composite score live
                score = (
                    float(row["on_time_score"]) if pd.isna(prof.on_time_delivery_pct) else float(prof.on_time_delivery_pct)
                ) * settings.SUPPLIER_WEIGHT_ON_TIME + (
                    float(row["quality_score"]) * settings.SUPPLIER_WEIGHT_QUALITY
                    + float(row["sell_through_score"]) * settings.SUPPLIER_WEIGHT_SELL_THROUGH
                    + float(row["margin_score"]) * settings.SUPPLIER_WEIGHT_MARGIN
                )
                score = round(score, 2)
                df.at[idx, "supplier_score"] = score
                df.at[idx, "recommendation"] = "Continue" if score >= 70 else ("Review" if score >= 50 else "Stop")
        df = df.sort_values("supplier_score", ascending=False).reset_index(drop=True)
        return df

    def payments(self, db: Session | None = None) -> pd.DataFrame:
        df = _load_parquet("d3_analytics/payment_schedules.parquet")
        if df.empty or db is None:
            return df
        statuses = {p.inward_no: p for p in db.query(PaymentStatus).all()}
        profiles = {p.supplier_key: p for p in db.query(SupplierProfile).all()}
        df = df.copy()
        if profiles:
            for idx, row in df.iterrows():
                prof = profiles.get(str(row["supplier"]).upper())
                if prof:
                    credit = int(prof.credit_days)
                    df.at[idx, "credit_days"] = credit
                    df.at[idx, "estimated_due_date"] = row["inward_date"] + pd.Timedelta(days=credit)
        if statuses:
            df["payment_status"] = df["inward_no"].map(
                lambda k: statuses[k].status if k in statuses else "Unknown"
            )
            df["paid_date"] = df["inward_no"].map(
                lambda k: statuses[k].paid_date if k in statuses else None
            )
        else:
            df["paid_date"] = None
        return df

    def liquidation(self, db: Session | None = None) -> pd.DataFrame:
        df = _load_parquet("d3_analytics/liquidation.parquet")
        if df.empty:
            return df
        df = df.copy()
        df["approval_status"] = np.where(df["requires_approval"], "Pending Approval", "Not Required")
        df["approved_by"] = None
        if db is not None:
            approvals = {a.approval_key: a for a in db.query(LiquidationApproval).all()}
            if approvals:
                for idx, row in df.iterrows():
                    key = f"{row['store']}::{row['product']}"
                    if key in approvals:
                        df.at[idx, "approval_status"] = approvals[key].status
                        df.at[idx, "approved_by"] = approvals[key].approved_by
        return df


store = DataStore()
