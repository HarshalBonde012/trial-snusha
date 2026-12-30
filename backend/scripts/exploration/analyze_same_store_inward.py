
import pandas as pd

PATH = "data/raw/inventory_inward/inward.xlsx"

df = pd.read_excel(PATH, engine="openpyxl")

def normalize(series):
    return series.astype("string").str.strip().str.casefold()

supplier = normalize(df["Supplier"])
branch = normalize(df["Branch"])

store_names = set(branch.dropna().unique())

exceptions = df[
    supplier.isin(store_names) & (supplier == branch)
].copy()

exceptions["_qty"] = pd.to_numeric(
    exceptions["Qty"], errors="coerce"
)

print("=" * 65)
print("SAME-STORE INWARD INVESTIGATION")
print("=" * 65)

print("\nException rows:", len(exceptions))
print(
    "Unique inward documents:",
    exceptions["Inward No"].nunique()
)
print(
    "Unique barcodes:",
    exceptions["Barcode"].nunique(dropna=True)
)
print(
    "Missing barcodes:",
    exceptions["Barcode"].isna().sum()
)
print(
    "Total quantity:",
    exceptions["_qty"].sum()
)
print(
    "Missing purchase rates:",
    exceptions["Purchase Rate"].isna().sum()
)

print("\nQuantity distribution:")
print(exceptions["_qty"].describe().round(2).to_string())

print("\nSame-store exception investigation completed.")
