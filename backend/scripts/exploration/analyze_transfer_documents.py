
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

candidates["_date"] = pd.to_datetime(
    candidates["Inward Date"],
    errors="coerce"
)

candidates["_qty"] = pd.to_numeric(
    candidates["Qty"],
    errors="coerce"
)

documents = candidates.groupby("Inward No").agg(
    line_count=("Inward No", "size"),
    sender_count=("Supplier", lambda x: normalize(x).nunique()),
    receiver_count=("Branch", lambda x: normalize(x).nunique()),
    date_count=("_date", "nunique"),
    total_quantity=("_qty", "sum"),
)

print("=" * 65)
print("TRANSFER DOCUMENT INVESTIGATION")
print("=" * 65)

print("\nTotal transfer line records:", len(candidates))
print("Unique transfer documents:", len(documents))

print("\nDocuments with multiple product lines:")
print(int((documents["line_count"] > 1).sum()))

print("\nDocuments with multiple sending stores:")
print(int((documents["sender_count"] > 1).sum()))

print("\nDocuments with multiple receiving stores:")
print(int((documents["receiver_count"] > 1).sum()))

print("\nDocuments with multiple dates:")
print(int((documents["date_count"] > 1).sum()))

print("\nTotal transfer quantity:")
print(round(candidates["_qty"].sum(), 2))

print("\nDocument line-count distribution:")
print(documents["line_count"].value_counts().sort_index().to_string())

print("\nTransfer document investigation completed.")
