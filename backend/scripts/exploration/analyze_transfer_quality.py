
import pandas as pd

PATH = "data/raw/inventory_inward/inward.xlsx"

df = pd.read_excel(PATH, engine="openpyxl")

def normalize(series):
    return series.astype("string").str.strip().str.casefold()

supplier = normalize(df["Supplier"])
branch = normalize(df["Branch"])

store_names = set(branch.dropna().unique())

candidates = df[
    supplier.isin(store_names) & (supplier != branch)
].copy()

print("=" * 65)
print("TRANSFER DATA QUALITY ANALYSIS")
print("=" * 65)

print("\nGenuine transfer candidates:", len(candidates))

columns = [
    "Inward No",
    "Inward Date",
    "Barcode",
    "Qty",
    "Purchase Rate",
    "Branch",
    "Supplier",
]

for col in columns:
    if col not in candidates.columns:
        continue

    print(f"\n{col}")
    print("Missing:", int(candidates[col].isna().sum()))

print("\nUnique document numbers:")
print(candidates["Inward No"].nunique(dropna=True))

print("\nUnique barcodes:")
print(candidates["Barcode"].nunique(dropna=True))

print("\nQuantity summary:")
print(
    pd.to_numeric(candidates["Qty"], errors="coerce")
    .describe()
    .round(2)
    .to_string()
)

print("\nDate validity:")
dates = pd.to_datetime(candidates["Inward Date"], errors="coerce")
print("Valid dates:", int(dates.notna().sum()))
print("Invalid dates:", int(dates.isna().sum()))

print("\nTransfer quality analysis completed.")
