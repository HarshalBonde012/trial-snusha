
from pathlib import Path
import pandas as pd

FILES = {
    "sales": {
        "path": "data/raw/sales/sales.xlsx",
        "columns": ["BillNo", "SKU", "Barcode", "branchid", "Supplier"],
    },
    "inventory_inward": {
        "path": "data/raw/inventory_inward/inward.xlsx",
        "columns": ["Inward No", "Barcode", "Supplier", "Branch", "onlinecode"],
    },
    "supplier_returns": {
        "path": "data/raw/supplier_returns/supplier_return.xlsx",
        "columns": ["GRRNo", "Supplier", "Branch", "branchid"],
    },
    "customer_returns_designer": {
        "path": "data/raw/customer_returns/designer/cs_designer.xlsx",
        "columns": ["RMemoNo", "AgainstBillNo", "Barcode", "Final_Product", "Branch"],
    },
    "customer_returns_silk": {
        "path": "data/raw/customer_returns/silk/cs_silk.xlsx",
        "columns": ["RMemoNo", "AgainstBillNo", "branchid", "Branch"],
    },
}


def clean_identifier(series):
    return series.astype("string").str.strip().replace("", pd.NA)


def inspect_dataset(name, config):
    path = Path(config["path"])
    df = pd.read_excel(path, engine="openpyxl")

    print("\n" + "=" * 65)
    print(f"DATASET: {name.upper()}")
    print("=" * 65)

    for col in config["columns"]:
        if col not in df.columns:
            print(f"{col}: COLUMN NOT FOUND")
            continue

        values = clean_identifier(df[col])
        valid = values.dropna()

        print(f"\nColumn: {col}")
        print(f"Missing: {values.isna().sum():,}")
        print(f"Unique values: {valid.nunique():,}")
        print(f"Duplicate occurrences: {valid.duplicated().sum():,}")
        print(f"Completeness: {values.notna().mean() * 100:.2f}%")


def check_barcode_sku_mapping():
    print("\n" + "=" * 65)
    print("BARCODE TO SKU MAPPING CHECK")
    print("=" * 65)

    sales = pd.read_excel(
        "data/raw/sales/sales.xlsx",
        usecols=["SKU", "Barcode"],
        engine="openpyxl"
    )

    sales["SKU"] = clean_identifier(sales["SKU"])
    sales["Barcode"] = clean_identifier(sales["Barcode"])

    mapping = sales.dropna(subset=["SKU", "Barcode"])

    barcode_to_sku = mapping.groupby("Barcode")["SKU"].nunique()
    sku_to_barcode = mapping.groupby("SKU")["Barcode"].nunique()

    print("Rows with both identifiers:", len(mapping))
    print(
        "Barcodes associated with multiple SKUs:",
        int((barcode_to_sku > 1).sum())
    )
    print(
        "SKUs associated with multiple barcodes:",
        int((sku_to_barcode > 1).sum())
    )


def main():
    for name, config in FILES.items():
        inspect_dataset(name, config)

    check_barcode_sku_mapping()

    print("\nIDENTIFIER INSPECTION COMPLETED.")


if __name__ == "__main__":
    main()
