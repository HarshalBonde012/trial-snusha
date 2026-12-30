
import pandas as pd

PATH = "data/raw/sales/sales.xlsx"

df = pd.read_excel(
    PATH,
    usecols=[
        "SKU", "Barcode", "BillDate",
        "Itemname", "Design", "Color", "ItemSize"
    ],
    engine="openpyxl"
)

def clean(series):
    return (
        series.astype("string")
        .str.strip()
        .replace("", pd.NA)
    )

for col in ["SKU", "Barcode", "Itemname", "Design", "Color", "ItemSize"]:
    df[col] = clean(df[col])

df["BillDate"] = pd.to_datetime(df["BillDate"], errors="coerce")

df = df.dropna(subset=["SKU", "Barcode"])

print("=" * 75)
print("DETAILED PRODUCT MAPPING CONFLICT INVESTIGATION")
print("=" * 75)

# --------------------------------------------------
# 1. Barcode -> Multiple SKUs
# --------------------------------------------------

barcode_stats = df.groupby("Barcode").agg(
    sku_count=("SKU", "nunique"),
    rows=("SKU", "size")
)

barcode_conflicts = barcode_stats[barcode_stats["sku_count"] > 1]

print("\n1. BARCODE -> MULTIPLE SKUs")
print("Total conflicts:", len(barcode_conflicts))
print("Affected rows:", barcode_conflicts["rows"].sum())

for barcode in barcode_conflicts.index:

    records = df[df["Barcode"] == barcode]

    print("\nBarcode:", barcode)
    print("Transaction rows:", len(records))
    print("SKUs:", records["SKU"].dropna().unique().tolist())

    for col in ["Itemname", "Design", "Color", "ItemSize"]:
        print(
            f"{col}:",
            records[col].dropna().unique().tolist()
        )

    print("First seen:", records["BillDate"].min())
    print("Last seen:", records["BillDate"].max())


# --------------------------------------------------
# 2. SKU -> Multiple Barcodes
# --------------------------------------------------

sku_stats = df.groupby("SKU").agg(
    barcode_count=("Barcode", "nunique"),
    rows=("Barcode", "size")
)

sku_conflicts = sku_stats[sku_stats["barcode_count"] > 1]

print("\n\n2. SKU -> MULTIPLE BARCODES")
print("Total conflicts:", len(sku_conflicts))
print("Affected rows:", sku_conflicts["rows"].sum())

for sku in sku_conflicts.index:

    records = df[df["SKU"] == sku]

    print("\nSKU:", sku)
    print("Transaction rows:", len(records))
    print("Barcodes:", records["Barcode"].dropna().unique().tolist())

    for col in ["Itemname", "Design", "Color", "ItemSize"]:
        print(
            f"{col}:",
            records[col].dropna().unique().tolist()
        )

    print("First seen:", records["BillDate"].min())
    print("Last seen:", records["BillDate"].max())


print("\n" + "=" * 75)
print("DETAILED PRODUCT MAPPING INVESTIGATION COMPLETED")
print("=" * 75)
