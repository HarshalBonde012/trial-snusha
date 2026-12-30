import json
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pandas as pd

from app.core.config import settings
from app.pipelines.common import safe_read_excel


# Canonical field -> candidate raw column names (case-insensitive matching)
CANONICAL_SCHEMA_CANDIDATES: Dict[str, Dict[str, List[str]]] = {
    "sales": {
        "store": ["Company", "Branch", "Store", "branchname"],
        "bill_no": ["BillNo", "Bill No", "InvoiceNo"],
        "date": ["BillDate", "Date", "SaleDate"],
        "product": ["finalproduct", "Final Product", "Product", "SKU"],
        "sku": ["SKU", "finalproduct", "Product"],
        "barcode": ["Barcode"],
        "category": ["Departments", "Department", "Category"],
        "sub_category": ["Section", "SubCategory", "Sub-category"],
        "item": ["Item", "Itemname"],
        "color": ["Color", "Colour"],
        "theme": ["Design", "Theme"],
        "supplier": ["Supplier", "Vendor"],
        "qty": ["Qty", "Quantity"],
        "selling_price": ["Salling price", "Selling Price", "Sale Rate", "Rate"],
        "mrp": ["MRP"],
        "unit_cost": ["Pur.Rate", "Purchase Rate", "Cost", "Unit Cost"],
        "net_amt": ["NetAmt", "Amount", "Total"],
    },
    "inward": {
        "store": ["Branch", "Store", "Company"],
        "for_branch": ["ForBranch", "For Branch"],
        "supplier": ["Supplier", "Vendor"],
        "inward_no": ["Inward No", "InwardNo", "DocNo"],
        "inward_date": ["Inward Date", "InwardDate", "Date"],
        "inv_date": ["InvDate", "Invoice Date"],
        "category": ["Departments", "Department", "Category"],
        "sub_category": ["Section", "SubCategory", "Sub-category"],
        "item": ["Item"],
        "product": ["Final Product", "finalproduct", "Product"],
        "color": ["Color", "Colour"],
        "theme": ["Design", "Theme"],
        "barcode": ["Barcode"],
        "qty": ["Qty", "Quantity"],
        "unit_cost": ["AfterDisPurRate", "Purchase Rate", "Cost", "Unit Cost"],
        "purchase_rate": ["Purchase Rate", "Cost"],
        "sale_rate": ["Sale Rate", "Selling Price"],
        "mrp": ["MRP"],
    },
    "supplier_returns": {
        "store": ["Branch", "Store"],
        "supplier": ["Supplier", "Vendor"],
        "city": ["City"],
        "grr_no": ["GRRNo", "ReturnNo"],
        "date": ["Date"],
        "qty": ["TotalQty", "Qty", "Quantity"],
        "net_amt": ["NetAmt", "GrossAmt", "Amount"],
        "status": ["Status"],
        "approve_status": ["Approve Status", "ApproveStatus"],
        "remark": ["Remark"],
    },
    "customer_returns_designer": {
        "store": ["Branch", "Store"],
        "memo_no": ["RMemoNo"],
        "date": ["RMemoDate", "Date"],
        "against_bill_no": ["AgainstBillNo"],
        "product": ["Final_Product", "Final Product", "Product"],
        "barcode": ["Barcode"],
        "item": ["Item"],
        "theme": ["Design", "Theme"],
        "color": ["Color", "Colour"],
        "qty": ["Qty", "Quantity"],
        "amount": ["Amt", "Amount", "Rate"],
    },
    "customer_returns_silk": {
        "store": ["Branch", "Store"],
        "memo_no": ["RMemoNo"],
        "date": ["RMemoDate", "Date"],
        "against_bill_no": ["AgainstBillNo"],
        "qty": ["ReturnQty", "Qty", "Quantity"],
        "amount": ["ReturnAmt", "BillAmount", "Amount"],
        "reason": ["Return Reason", "Reason"],
    },
    "stock": {
        "store": ["Store", "Branch", "Company"],
        "product": ["Product", "Final Product", "finalproduct", "SKU"],
        "qty": ["Quantity on hand", "Qty", "Quantity", "Stock"],
        "unit_cost": ["Unit Cost", "Cost", "Purchase Rate", "Pur.Rate"],
    },
    "product": {
        "product": ["Product", "Final Product", "finalproduct", "SKU"],
        "category": ["Category", "Departments", "Department"],
        "sub_category": ["Sub-category", "SubCategory", "Section"],
        "color": ["Colour", "Color"],
        "theme": ["Theme", "Design"],
        "unit_cost": ["Unit Cost", "Cost", "Purchase Rate"],
        "picture_link": ["Picture link", "Picture", "Image", "Image URL", "picture_link"],
        "supplier": ["Supplier", "Vendor"],
    },
    "supplier": {
        "supplier": ["Supplier", "Name", "Vendor"],
        "city": ["City", "Location"],
        "credit_days": ["Credit days", "CreditDays", "credit_days"],
        "lead_time_days": ["Lead time", "LeadTime", "lead_time_days"],
    },
}


def discover_source_files() -> Dict[str, Path]:
    """Locate active source Excel files (uploads override raw defaults)."""
    raw = settings.raw_data_path
    uploads = settings.upload_path
    defaults = {
        "sales": raw / "sales" / "sales.xlsx",
        "inward": raw / "inventory_inward" / "inward.xlsx",
        "supplier_returns": raw / "supplier_returns" / "supplier_return.xlsx",
        "customer_returns_designer": raw / "customer_returns" / "designer" / "cs_designer.xlsx",
        "customer_returns_silk": raw / "customer_returns" / "silk" / "cs_silk.xlsx",
        "stock": uploads / "stock.xlsx",
        "product": uploads / "product.xlsx",
        "supplier": uploads / "supplier.xlsx",
    }
    active: Dict[str, Path] = {}
    for name, default_path in defaults.items():
        override = uploads / f"{name}.xlsx"
        if override.exists():
            active[name] = override
        elif default_path.exists():
            active[name] = default_path
    return active


def infer_schema_mapping(dataset_name: str, columns: List[str]) -> Tuple[Dict[str, Optional[str]], List[str]]:
    """Auto-map raw columns to canonical schema fields."""
    col_lookup = {str(c).strip().casefold(): str(c).strip() for c in columns}
    candidates = CANONICAL_SCHEMA_CANDIDATES.get(dataset_name, {})
    mapping: Dict[str, Optional[str]] = {}
    used_cols = set()

    for canonical, options in candidates.items():
        matched = None
        for opt in options:
            key = opt.strip().casefold()
            if key in col_lookup:
                matched = col_lookup[key]
                used_cols.add(matched)
                break
        mapping[canonical] = matched

    unmapped = [c for c in columns if c not in used_cols]
    return mapping, unmapped


def run_d0_d1() -> Dict[str, dict]:
    """Load raw Excel files -> D0 Parquet -> D1 schema mapping JSON & approved mapping."""
    d0_dir = settings.processed_data_path / "d0_raw"
    d1_dir = settings.processed_data_path / "d1_schema_mapped"
    d0_dir.mkdir(parents=True, exist_ok=True)
    d1_dir.mkdir(parents=True, exist_ok=True)

    sources = discover_source_files()
    summary: Dict[str, dict] = {}

    for name, path in sources.items():
        df = safe_read_excel(path)

        # Normalize mixed object columns to string so Parquet write never fails
        for col in df.columns:
            if df[col].dtype == "object":
                df[col] = df[col].astype("string")

        d0_path = d0_dir / f"{name}.parquet"
        df.to_parquet(d0_path, index=False)

        mapping, unmapped = infer_schema_mapping(name, list(df.columns))
        mapping_meta = {
            "dataset_name": name,
            "source_file": str(path),
            "rows": int(len(df)),
            "columns": int(len(df.columns)),
            "mapping": mapping,
            "unmapped_columns": unmapped[:30],
            "approved": True,
        }
        (d1_dir / f"{name}_schema.json").write_text(json.dumps(mapping_meta, indent=2), encoding="utf-8")

        # Apply canonical rename for D1
        rename_map = {src: canon for canon, src in mapping.items() if src and src in df.columns}
        d1_df = df.rename(columns=rename_map)
        # Drop duplicate columns that may result if two canonical fields mapped to same raw col
        d1_df = d1_df.loc[:, ~d1_df.columns.duplicated()]
        d1_df.to_parquet(d1_dir / f"{name}.parquet", index=False)

        summary[name] = {
            "source_file": path.name,
            "rows": int(len(df)),
            "raw_columns": int(len(df.columns)),
            "mapped_fields": sum(1 for v in mapping.values() if v),
            "total_canonical_fields": len(mapping),
        }

    (d1_dir / "d1_manifest.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary
