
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

# Identify genuine inter-store transfer candidates.
supplier = normalize(inventory["Supplier"])
branch = normalize(inventory["Branch"])

store_names = set(branch.dropna().unique())

transfers = inventory[
    supplier.isin(store_names) & (supplier != branch)
].copy()

missing = transfers[clean(transfers["Barcode"]).isna()].copy()

# Build normalized product reference from inventory.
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
}).dropna().drop_duplicates()

candidate_barcodes = set()

for _, row in missing.iterrows():

    matches = inventory_ref[
        (inventory_ref["design"] == normalize(
            pd.Series([row["Design"]])
        ).iloc[0])
        &
        (inventory_ref["color"] == normalize(
            pd.Series([row["Color"]])
        ).iloc[0])
        &
        (inventory_ref["product"] == normalize(
            pd.Series([row["Final Product"]])
        ).iloc[0])
    ]

    candidate_barcodes.update(matches["barcode"].tolist())

# Exclude barcode not found in the required historical datasets.
EXCLUDED_BARCODES = {"10020491"}

candidate_barcodes -= EXCLUDED_BARCODES

print("=" * 65)
print("CANDIDATE BARCODE VALIDATION")
print("=" * 65)

print("\nCandidate barcodes:", len(candidate_barcodes))

sales_present = sales_ref[
    sales_ref["barcode"].isin(candidate_barcodes)
]

print(
    "Candidate barcodes found in Sales:",
    sales_present["barcode"].nunique()
)

print(
    "Candidate barcodes absent from Sales:",
    len(candidate_barcodes - set(sales_present["barcode"]))
)

# Check product identity consistency for candidate barcodes.
combined = pd.concat(
    [
        inventory_ref.assign(source="Inventory"),
        sales_ref.assign(source="Sales")
    ],
    ignore_index=True
)

candidate_records = combined[
    combined["barcode"].isin(candidate_barcodes)
]

identity_counts = candidate_records.groupby("barcode").agg(
    design_count=("design", "nunique"),
    color_count=("color", "nunique"),
    product_count=("product", "nunique"),
)

print("\nCandidate identity validation:")
print(
    "Barcodes with conflicting designs:",
    int((identity_counts["design_count"] > 1).sum())
)
print(
    "Barcodes with conflicting colors:",
    int((identity_counts["color_count"] > 1).sum())
)
print(
    "Barcodes with conflicting product names:",
    int((identity_counts["product_count"] > 1).sum())
)

print("\nCandidate barcode validation completed.")
