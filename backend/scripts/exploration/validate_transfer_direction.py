
import pandas as pd

PATH = "data/raw/inventory_inward/inward.xlsx"

df = pd.read_excel(PATH, engine="openpyxl")

def normalize(series):
    return (
        series.astype("string")
        .str.strip()
        .str.casefold()
    )

supplier = normalize(df["Supplier"])
branch = normalize(df["Branch"])

branch_names = set(branch.dropna().unique())

candidates = df[supplier.isin(branch_names)].copy()

candidates["sender"] = normalize(candidates["Supplier"])
candidates["receiver"] = normalize(candidates["Branch"])

same_store = candidates["sender"] == candidates["receiver"]
different_store = candidates["sender"] != candidates["receiver"]

print("=" * 65)
print("TRANSFER DIRECTION VALIDATION")
print("=" * 65)

print("Transfer candidates:", len(candidates))
print("Same sender and receiver:", int(same_store.sum()))
print("Different sender and receiver:", int(different_store.sum()))

print("\nDirection validation by receiving store:")

print(
    candidates.groupby(
        ["receiver", "sender"],
        dropna=False
    ).size().to_string()
)

print("\nTransfer direction validation completed.")
