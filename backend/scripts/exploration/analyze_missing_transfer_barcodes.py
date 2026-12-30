
import pandas as pd

PATH = "data/raw/inventory_inward/inward.xlsx"

df = pd.read_excel(PATH, engine="openpyxl")

def normalize(series):
    return series.astype("string").str.strip().str.casefold()

supplier = normalize(df["Supplier"])
branch = normalize(df["Branch"])

store_names = set(branch.dropna().unique())

transfers = df[
    supplier.isin(store_names) & (supplier != branch)
].copy()

missing = transfers[transfers["Barcode"].isna()].copy()

alternative_columns = [
    "Inward No",
    "Inward Date",
    "Branch",
    "Supplier",
    "Qty",
    "Purchase Rate",
    "Design",
    "Color",
    "Size",
    "Final Product",
    "Item",
    "onlinecode",
]

print("=" * 65)
print("MISSING TRANSFER BARCODE INVESTIGATION")
print("=" * 65)

print("\nTransfer rows:", len(transfers))
print("Missing barcode rows:", len(missing))

for column in alternative_columns:
    if column not in missing.columns:
        continue

    values = missing[column]
    nonempty = values.notna() & values.astype("string").str.strip().ne("")

    print(f"\n{column}")
    print("Non-empty:", int(nonempty.sum()))
    print("Missing/blank:", int((~nonempty).sum()))
    print("Unique non-empty:", values[nonempty].nunique())

print("\nTotal quantity of missing-barcode rows:")
print(pd.to_numeric(missing["Qty"], errors="coerce").sum())

print("\nMissing barcode investigation completed.")
