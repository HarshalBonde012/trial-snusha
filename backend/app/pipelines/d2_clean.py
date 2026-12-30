import json
from typing import Dict

import numpy as np
import pandas as pd

from app.core.config import settings
from app.pipelines.common import (
    calc_gross_margin_pct,
    is_charge_item,
    normalize_product,
    normalize_store,
    normalize_supplier,
    normalize_text,
)


def _read_d1(name: str) -> pd.DataFrame:
    path = settings.processed_data_path / "d1_schema_mapped" / f"{name}.parquet"
    if not path.exists():
        return pd.DataFrame()
    return pd.read_parquet(path)


def _safe_series(df: pd.DataFrame, col: str, default=None) -> pd.Series:
    if col in df.columns:
        return df[col]
    return pd.Series([default] * len(df), index=df.index)


def run_d2() -> Dict[str, dict]:
    """Data engineering & validation: D1 -> D2 cleaned curated Parquet datasets."""
    d2_dir = settings.processed_data_path / "d2_cleaned"
    d2_dir.mkdir(parents=True, exist_ok=True)

    sales_raw = _read_d1("sales")
    inward_raw = _read_d1("inward")
    sup_ret_raw = _read_d1("supplier_returns")
    cust_des_raw = _read_d1("customer_returns_designer")
    cust_silk_raw = _read_d1("customer_returns_silk")
    product_upload = _read_d1("product")
    supplier_upload = _read_d1("supplier")
    stock_upload = _read_d1("stock")

    # 1. Clean Supplier Returns & build Supplier -> City lookup
    supplier_cities: Dict[str, str] = {}
    if not sup_ret_raw.empty:
        sr = pd.DataFrame({
            "store": _safe_series(sup_ret_raw, "store", "").map(normalize_store),
            "supplier": _safe_series(sup_ret_raw, "supplier", "").map(normalize_supplier),
            "city": _safe_series(sup_ret_raw, "city", "").map(normalize_text).replace("", "Unknown"),
            "grr_no": _safe_series(sup_ret_raw, "grr_no", "").map(normalize_text),
            "date": pd.to_datetime(_safe_series(sup_ret_raw, "date"), errors="coerce"),
            "qty": pd.to_numeric(_safe_series(sup_ret_raw, "qty", 0), errors="coerce").fillna(0.0).clip(lower=0),
            "net_amt": pd.to_numeric(_safe_series(sup_ret_raw, "net_amt", 0), errors="coerce").fillna(0.0).clip(lower=0),
            "status": _safe_series(sup_ret_raw, "status", "A").map(normalize_text),
            "approve_status": _safe_series(sup_ret_raw, "approve_status", "Yes").map(normalize_text),
        })
        sr = sr.dropna(subset=["date"]).drop_duplicates()
        for sup, grp in sr[sr["city"] != "Unknown"].groupby("supplier"):
            supplier_cities[sup] = grp["city"].mode().iloc[0]
        sr.to_parquet(d2_dir / "supplier_returns.parquet", index=False)
    else:
        sr = pd.DataFrame(columns=["store", "supplier", "city", "grr_no", "date", "qty", "net_amt", "status", "approve_status"])

    # Enrich cities from uploaded supplier.xlsx if provided
    supplier_credit_map: Dict[str, int] = {}
    supplier_lead_map: Dict[str, int] = {}
    if not supplier_upload.empty:
        for _, row in supplier_upload.iterrows():
            s_name = normalize_supplier(row.get("supplier", ""))
            if not s_name or s_name == "UNKNOWN SUPPLIER":
                continue
            city = normalize_text(row.get("city", ""))
            if city:
                supplier_cities[s_name] = city
            if pd.notna(row.get("credit_days")):
                supplier_credit_map[s_name] = int(max(0, float(row.get("credit_days"))))
            if pd.notna(row.get("lead_time_days")):
                supplier_lead_map[s_name] = int(max(1, float(row.get("lead_time_days"))))

    # 2. Clean Sales
    sales = pd.DataFrame()
    if not sales_raw.empty:
        sales = pd.DataFrame({
            "store": _safe_series(sales_raw, "store", "").map(normalize_store),
            "bill_no": _safe_series(sales_raw, "bill_no", "").map(normalize_text),
            "date": pd.to_datetime(_safe_series(sales_raw, "date"), errors="coerce"),
            "product": _safe_series(sales_raw, "product", "").map(normalize_product),
            "sku": _safe_series(sales_raw, "sku", "").map(normalize_product),
            "barcode": _safe_series(sales_raw, "barcode", "").map(normalize_text),
            "category": _safe_series(sales_raw, "category", "GENERAL").map(normalize_text).replace("", "GENERAL").str.upper(),
            "sub_category": _safe_series(sales_raw, "sub_category", "GENERAL").map(normalize_text).replace("", "GENERAL").str.upper(),
            "color": _safe_series(sales_raw, "color", "").map(normalize_text).replace("", "Assorted").str.title(),
            "theme": _safe_series(sales_raw, "theme", "").map(normalize_text).replace("", "Classic").str.title(),
            "supplier": _safe_series(sales_raw, "supplier", "").map(normalize_supplier),
            "qty": pd.to_numeric(_safe_series(sales_raw, "qty", 1), errors="coerce").fillna(0.0).clip(lower=0),
            "selling_price": pd.to_numeric(_safe_series(sales_raw, "selling_price", 0), errors="coerce").fillna(0.0).clip(lower=0),
            "unit_cost": pd.to_numeric(_safe_series(sales_raw, "unit_cost", 0), errors="coerce").fillna(0.0).clip(lower=0),
            "net_amt": pd.to_numeric(_safe_series(sales_raw, "net_amt", 0), errors="coerce").fillna(0.0),
        })
        sales = sales.dropna(subset=["date"])
        sales["is_charge"] = [
            is_charge_item(p, c) for p, c in zip(sales["product"], sales["category"])
        ]
        # Compute missing unit_cost using revenue ratio fallback (20% cost for 80% baseline if 0)
        sales["revenue"] = np.where(sales["net_amt"] > 0, sales["net_amt"], sales["qty"] * sales["selling_price"])
        sales["effective_selling_price"] = np.where(
            sales["selling_price"] > 0,
            sales["selling_price"],
            np.where(sales["qty"] > 0, sales["revenue"] / sales["qty"], 0.0),
        )
        sales["gross_margin_pct"] = [
            calc_gross_margin_pct(sp, uc)
            for sp, uc in zip(sales["effective_selling_price"], sales["unit_cost"])
        ]
        sales["gross_profit"] = (sales["effective_selling_price"] - sales["unit_cost"]) * sales["qty"]
        sales["supplier_city"] = sales["supplier"].map(lambda s: supplier_cities.get(s, "Unknown"))
        sales = sales.drop_duplicates()
        sales.to_parquet(d2_dir / "sales.parquet", index=False)

    # 3. Clean Inward (detect inter-store transfers & non-merchandise charges)
    store_names_set = {"SNUSHA", "SNUSHA DESIGNER"}
    inward = pd.DataFrame()
    if not inward_raw.empty:
        inward = pd.DataFrame({
            "store": _safe_series(inward_raw, "store", "").map(normalize_store),
            "supplier": _safe_series(inward_raw, "supplier", "").map(normalize_supplier),
            "inward_no": _safe_series(inward_raw, "inward_no", "").map(normalize_text),
            "inward_date": pd.to_datetime(_safe_series(inward_raw, "inward_date"), errors="coerce"),
            "category": _safe_series(inward_raw, "category", "GENERAL").map(normalize_text).replace("", "GENERAL").str.upper(),
            "sub_category": _safe_series(inward_raw, "sub_category", "GENERAL").map(normalize_text).replace("", "GENERAL").str.upper(),
            "product": _safe_series(inward_raw, "product", "").map(normalize_product),
            "color": _safe_series(inward_raw, "color", "").map(normalize_text).replace("", "Assorted").str.title(),
            "theme": _safe_series(inward_raw, "theme", "").map(normalize_text).replace("", "Classic").str.title(),
            "barcode": _safe_series(inward_raw, "barcode", "").map(normalize_text),
            "qty": pd.to_numeric(_safe_series(inward_raw, "qty", 0), errors="coerce").fillna(0.0).clip(lower=0),
            "unit_cost": pd.to_numeric(_safe_series(inward_raw, "unit_cost", 0), errors="coerce").fillna(0.0).clip(lower=0),
            "sale_rate": pd.to_numeric(_safe_series(inward_raw, "sale_rate", 0), errors="coerce").fillna(0.0).clip(lower=0),
            "mrp": pd.to_numeric(_safe_series(inward_raw, "mrp", 0), errors="coerce").fillna(0.0).clip(lower=0),
        })
        inward = inward.dropna(subset=["inward_date"])
        inward["is_charge"] = [
            is_charge_item(p, c) for p, c in zip(inward["product"], inward["category"])
        ]
        inward["is_transfer"] = inward["supplier"].isin(store_names_set)
        inward["total_cost"] = inward["qty"] * inward["unit_cost"]
        inward["supplier_city"] = inward["supplier"].map(lambda s: supplier_cities.get(s, "Unknown"))
        inward = inward.drop_duplicates()
        inward.to_parquet(d2_dir / "inward.parquet", index=False)

    # 4. Clean Customer Returns (unified)
    cust_frames = []
    if not cust_des_raw.empty:
        cust_frames.append(pd.DataFrame({
            "store": "SNUSHA DESIGNER",
            "memo_no": _safe_series(cust_des_raw, "memo_no", "").map(normalize_text),
            "date": pd.to_datetime(_safe_series(cust_des_raw, "date"), errors="coerce"),
            "product": _safe_series(cust_des_raw, "product", "").map(normalize_product),
            "qty": pd.to_numeric(_safe_series(cust_des_raw, "qty", 1), errors="coerce").fillna(1.0).clip(lower=0),
            "amount": pd.to_numeric(_safe_series(cust_des_raw, "amount", 0), errors="coerce").fillna(0.0).clip(lower=0),
            "source": "designer",
        }))
    if not cust_silk_raw.empty:
        cust_frames.append(pd.DataFrame({
            "store": "SNUSHA",
            "memo_no": _safe_series(cust_silk_raw, "memo_no", "").map(normalize_text),
            "date": pd.to_datetime(_safe_series(cust_silk_raw, "date"), errors="coerce"),
            "product": "GENERAL RETURN",
            "qty": pd.to_numeric(_safe_series(cust_silk_raw, "qty", 1), errors="coerce").fillna(1.0).clip(lower=0),
            "amount": pd.to_numeric(_safe_series(cust_silk_raw, "amount", 0), errors="coerce").fillna(0.0).clip(lower=0),
            "source": "silk",
        }))
    if cust_frames:
        cust_ret = pd.concat(cust_frames, ignore_index=True).dropna(subset=["date"])
        cust_ret.to_parquet(d2_dir / "customer_returns.parquet", index=False)
    else:
        cust_ret = pd.DataFrame(columns=["store", "memo_no", "date", "product", "qty", "amount", "source"])

    # 5. Build Unified Product Master (joined with Supplier name, city, picture_link)
    prod_rows = []
    if not sales.empty:
        s_merch = sales[~sales["is_charge"]]
        s_prod = s_merch.groupby("product").agg(
            category=("category", lambda x: x.mode().iloc[0] if len(x.mode()) else "GENERAL"),
            sub_category=("sub_category", lambda x: x.mode().iloc[0] if len(x.mode()) else "GENERAL"),
            color=("color", lambda x: x.mode().iloc[0] if len(x.mode()) else "Assorted"),
            theme=("theme", lambda x: x.mode().iloc[0] if len(x.mode()) else "Classic"),
            supplier=("supplier", lambda x: x[x != "UNKNOWN SUPPLIER"].mode().iloc[0] if len(x[x != "UNKNOWN SUPPLIER"].mode()) else "UNKNOWN SUPPLIER"),
            avg_selling_price=("effective_selling_price", "mean"),
            avg_unit_cost=("unit_cost", "mean"),
            total_sold_qty=("qty", "sum"),
            total_revenue=("revenue", "sum"),
            last_sale_date=("date", "max"),
        ).reset_index()
        prod_rows.append(s_prod)

    if not inward.empty:
        iw_merch = inward[(~inward["is_charge"]) & (~inward["is_transfer"])]
        iw_prod = iw_merch.groupby("product").agg(
            iw_category=("category", lambda x: x.mode().iloc[0] if len(x.mode()) else "GENERAL"),
            iw_sub_category=("sub_category", lambda x: x.mode().iloc[0] if len(x.mode()) else "GENERAL"),
            iw_color=("color", lambda x: x.mode().iloc[0] if len(x.mode()) else "Assorted"),
            iw_theme=("theme", lambda x: x.mode().iloc[0] if len(x.mode()) else "Classic"),
            iw_supplier=("supplier", lambda x: x.mode().iloc[0] if len(x.mode()) else "UNKNOWN SUPPLIER"),
            iw_unit_cost=("unit_cost", "mean"),
            iw_sale_rate=("sale_rate", "mean"),
            total_inward_qty=("qty", "sum"),
            last_inward_date=("inward_date", "max"),
            first_inward_date=("inward_date", "min"),
        ).reset_index()
    else:
        iw_prod = pd.DataFrame(columns=["product"])

    if prod_rows:
        products_master = prod_rows[0].merge(iw_prod, on="product", how="outer")
        products_master["category"] = products_master["category"].fillna(products_master.get("iw_category", "GENERAL")).fillna("GENERAL")
        products_master["sub_category"] = products_master["sub_category"].fillna(products_master.get("iw_sub_category", "GENERAL")).fillna("GENERAL")
        products_master["color"] = products_master["color"].fillna(products_master.get("iw_color", "Assorted")).fillna("Assorted")
        products_master["theme"] = products_master["theme"].fillna(products_master.get("iw_theme", "Classic")).fillna("Classic")
        products_master["supplier"] = products_master["supplier"].fillna(products_master.get("iw_supplier", "UNKNOWN SUPPLIER")).fillna("UNKNOWN SUPPLIER")
        products_master["unit_cost"] = np.where(
            products_master["avg_unit_cost"].fillna(0) > 0,
            products_master["avg_unit_cost"].fillna(0),
            products_master.get("iw_unit_cost", 0).fillna(0),
        )
        products_master["selling_price"] = np.where(
            products_master["avg_selling_price"].fillna(0) > 0,
            products_master["avg_selling_price"].fillna(0),
            products_master.get("iw_sale_rate", 0).fillna(0),
        )
        products_master["total_sold_qty"] = products_master["total_sold_qty"].fillna(0.0)
        products_master["total_inward_qty"] = products_master.get("total_inward_qty", pd.Series(0.0, index=products_master.index)).fillna(0.0)
        products_master["total_revenue"] = products_master["total_revenue"].fillna(0.0)
        products_master["supplier_city"] = products_master["supplier"].map(lambda s: supplier_cities.get(s, "Unknown"))
        products_master["picture_link"] = ""
        products_master["gross_margin_pct"] = [
            calc_gross_margin_pct(sp, uc)
            for sp, uc in zip(products_master["selling_price"], products_master["unit_cost"])
        ]

        # Apply uploaded product master picture links if present
        if not product_upload.empty:
            pic_map = {}
            for _, row in product_upload.iterrows():
                p = normalize_product(row.get("product", ""))
                pic = normalize_text(row.get("picture_link", ""))
                if p and pic:
                    pic_map[p] = pic
            products_master["picture_link"] = products_master["product"].map(lambda p: pic_map.get(p, ""))

        keep_cols = [
            "product", "category", "sub_category", "color", "theme",
            "supplier", "supplier_city", "picture_link",
            "unit_cost", "selling_price", "gross_margin_pct",
            "total_sold_qty", "total_inward_qty", "total_revenue",
            "last_sale_date", "last_inward_date", "first_inward_date",
        ]
        products_master = products_master[[c for c in keep_cols if c in products_master.columns]]
        products_master.to_parquet(d2_dir / "products_master.parquet", index=False)
    else:
        products_master = pd.DataFrame()

    # 6. Build Unified Supplier Master
    sup_frames = []
    if not inward.empty:
        iw_s = inward[(~inward["is_charge"]) & (~inward["is_transfer"])].groupby("supplier").agg(
            total_inward_qty=("qty", "sum"),
            total_inward_value=("total_cost", "sum"),
            inward_docs=("inward_no", "nunique"),
            last_inward_date=("inward_date", "max"),
        ).reset_index()
        sup_frames.append(iw_s)
    if not sales.empty:
        s_s = sales[(~sales["is_charge"]) & (sales["supplier"] != "UNKNOWN SUPPLIER")].groupby("supplier").agg(
            total_sold_qty=("qty", "sum"),
            total_revenue=("revenue", "sum"),
            total_gross_profit=("gross_profit", "sum"),
            avg_margin_pct=("gross_margin_pct", "mean"),
        ).reset_index()
        sup_frames.append(s_s)
    if not sr.empty:
        r_s = sr.groupby("supplier").agg(
            total_return_qty=("qty", "sum"),
            total_return_value=("net_amt", "sum"),
            return_docs=("grr_no", "nunique"),
        ).reset_index()
        sup_frames.append(r_s)

    if sup_frames:
        suppliers_master = sup_frames[0]
        for nxt in sup_frames[1:]:
            suppliers_master = suppliers_master.merge(nxt, on="supplier", how="outer")
        for col in [
            "total_inward_qty", "total_inward_value", "inward_docs",
            "total_sold_qty", "total_revenue", "total_gross_profit",
            "avg_margin_pct", "total_return_qty", "total_return_value", "return_docs",
        ]:
            if col not in suppliers_master.columns:
                suppliers_master[col] = 0.0
            else:
                suppliers_master[col] = suppliers_master[col].fillna(0.0)
        suppliers_master["city"] = suppliers_master["supplier"].map(lambda s: supplier_cities.get(s, "Unknown"))
        suppliers_master["credit_days"] = suppliers_master["supplier"].map(
            lambda s: supplier_credit_map.get(s, settings.DEFAULT_CREDIT_DAYS)
        )
        suppliers_master["lead_time_days"] = suppliers_master["supplier"].map(
            lambda s: supplier_lead_map.get(s, settings.DEFAULT_LEAD_TIME_DAYS)
        )
        suppliers_master = suppliers_master[suppliers_master["supplier"] != "UNKNOWN SUPPLIER"]
        suppliers_master.to_parquet(d2_dir / "suppliers_master.parquet", index=False)
    else:
        suppliers_master = pd.DataFrame()

    # 7. Save optional uploaded stock snapshot if provided
    if not stock_upload.empty:
        su = pd.DataFrame({
            "store": _safe_series(stock_upload, "store", "").map(normalize_store),
            "product": _safe_series(stock_upload, "product", "").map(normalize_product),
            "stock_on_hand": pd.to_numeric(_safe_series(stock_upload, "qty", 0), errors="coerce").fillna(0.0).clip(lower=0),
            "unit_cost": pd.to_numeric(_safe_series(stock_upload, "unit_cost", 0), errors="coerce").fillna(0.0).clip(lower=0),
        })
        su.to_parquet(d2_dir / "stock_uploaded.parquet", index=False)

    summary = {
        "sales_rows": int(len(sales)),
        "sales_charge_rows_flagged": int(sales["is_charge"].sum()) if not sales.empty else 0,
        "inward_rows": int(len(inward)),
        "inward_charge_rows_flagged": int(inward["is_charge"].sum()) if not inward.empty else 0,
        "inward_transfer_rows_flagged": int(inward["is_transfer"].sum()) if not inward.empty else 0,
        "supplier_return_rows": int(len(sr)),
        "customer_return_rows": int(len(cust_ret)),
        "products_master_count": int(len(products_master)),
        "suppliers_master_count": int(len(suppliers_master)),
        "supplier_cities_mapped": int(len(supplier_cities)),
    }
    (d2_dir / "d2_manifest.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary
