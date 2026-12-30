
import pandas as pd

INVENTORY_PATH = "data/raw/inventory_inward/inward.xlsx"
SALES_PATH = "data/raw/sales/sales.xlsx"

def clean(series):
    return (
        series.astype("string")
        .str.strip()
        .replace("", pd.NA)
    )

def normalize(series):
    return clean(series).str.casefold()

inventory = pd.read_excel(INVENTORY_PATH, engine="openpyxl")
sales = pd.read_excel(SALES_PATH, engine="openpyxl")

supplier = normalize(inventory["Supplier"])
branch = normalize(inventory["Branch"])

store_names = set(branch.dropna().unique())

transfers = inventory[
    supplier.isin(store_names) & (supplier != branch)
].copy()

missing = transfers[clean(transfers["Barcode"]).isna()]

inventory_ref = pd.DataFrame({
    "design": normalize(inventory["Design"]),
    "color": normalize(inventory["Color"]),
    "product": normalize(inventory["Final Product"]),
    "barcode": clean(inventory["Barcode"]),
}).dropna().drop_duplicates()

sales_ref = pd.DataFrame({
    "design": normalize(sales["Design"]),
    "color": normalize(sales["Color"]),
    "product": normalize(sales["finalproduct"]),
    "barcode": clean(sales["Barcode"]),
    "sku": clean(sales["SKU"]),
}).dropna(subset=["design", "color", "product", "barcode"])

candidate_barcodes = set()

for _, row in missing.iterrows():
    matches = inventory_ref[
        (inventory_ref["design"] == normalize(
            pd.Series([row["Design"]])
        ).iloc[0])
        & (inventory_ref["color"] == normalize(
            pd.Series([row["Color"]])
        ).iloc[0])
        & (inventory_ref["product"] == normalize(
            pd.Series([row["Final Product"]])
        ).iloc[0])
    ]

    candidate_barcodes.update(matches["barcode"])

# Exclude candidate barcode without historical Sales mapping
EXCLUDED_BARCODES = {"10020491"}

candidate_barcodes -= EXCLUDED_BARCODES

candidate_sales = sales_ref[
    sales_ref["barcode"].isin(candidate_barcodes)
]

sku_counts = candidate_sales.groupby("barcode")["sku"].nunique()

print("=" * 65)
print("CANDIDATE SKU MAPPING VALIDATION")
print("=" * 65)

print("Total candidate barcodes:", len(candidate_barcodes))
print("Candidates found in Sales:", candidate_sales["barcode"].nunique())

print(
    "Candidates with exactly one SKU:",
    int((sku_counts == 1).sum())
)

print(
    "Candidates with multiple SKUs:",
    int((sku_counts > 1).sum())
)

print(
    "Candidates without a Sales SKU:",
    len(candidate_barcodes - set(sku_counts.index))
)

print("\nSKU mapping validation completed.")
