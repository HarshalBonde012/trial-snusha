
import pandas as pd

PATH = "data/raw/sales/sales.xlsx"

df = pd.read_excel(
    PATH,
    usecols=["SKU", "Barcode", "BillDate", "Itemname", "Design", "Color", "ItemSize"],
    engine="openpyxl"
)

for col in ["SKU", "Barcode"]:
    df[col] = df[col].astype("string").str.strip()

df["BillDate"] = pd.to_datetime(df["BillDate"], errors="coerce")

# Remove records without either identifier.
df = df.dropna(subset=["SKU", "Barcode"])

print("=" * 65)
print("PRODUCT MAPPING INVESTIGATION")
print("=" * 65)

# Barcode linked to multiple SKUs.
barcode_map = (
    df.groupby("Barcode")
    .agg(
        sku_count=("SKU", "nunique"),
        transaction_rows=("SKU", "size"),
        first_seen=("BillDate", "min"),
        last_seen=("BillDate", "max"),
    )
)

barcode_conflicts = barcode_map[barcode_map["sku_count"] > 1]

print("\nBarcode-to-SKU conflicts:", len(barcode_conflicts))
print("Affected transaction rows:", barcode_conflicts["transaction_rows"].sum())

# SKU linked to multiple barcodes.
sku_map = (
    df.groupby("SKU")
    .agg(
        barcode_count=("Barcode", "nunique"),
        transaction_rows=("Barcode", "size"),
        first_seen=("BillDate", "min"),
        last_seen=("BillDate", "max"),
    )
)

sku_conflicts = sku_map[sku_map["barcode_count"] > 1]

print("\nSKU-to-barcode conflicts:", len(sku_conflicts))
print("Affected transaction rows:", sku_conflicts["transaction_rows"].sum())

# Check whether conflicts involve different product descriptions.
print("\nConflict classification")

barcode_rows = df[df["Barcode"].isin(barcode_conflicts.index)]

for col in ["Itemname", "Design", "Color", "ItemSize"]:
    if col in barcode_rows.columns:
        counts = barcode_rows.groupby("Barcode")[col].nunique(dropna=True)
        print(
            f"Barcodes with multiple {col} values:",
            int((counts > 1).sum())
        )

print("\nMapping investigation completed.")

