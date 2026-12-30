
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
for_branch = normalize(df["ForBranch"])

branch_names = set(branch.dropna().unique())
for_branch_names = set(for_branch.dropna().unique())

supplier_matches_branch = supplier.isin(branch_names)
supplier_matches_forbranch = supplier.isin(for_branch_names)

print("=" * 65)
print("INVENTORY TRANSFER INVESTIGATION")
print("=" * 65)

print("\nTotal inward rows:", len(df))

print(
    "Supplier matches Branch:",
    int(supplier_matches_branch.sum())
)

print(
    "Supplier matches ForBranch:",
    int(supplier_matches_forbranch.sum())
)

print(
    "Supplier matches either:",
    int(
        (supplier_matches_branch | supplier_matches_forbranch).sum()
    )
)

print(
    "Supplier does not match either:",
    int(
        (~(supplier_matches_branch | supplier_matches_forbranch)).sum()
    )
)

print("\nTransfer candidate rows by receiving Branch:")
print(
    df.loc[
        supplier_matches_branch | supplier_matches_forbranch
    ].groupby("Branch", dropna=False)
    .size()
    .to_string()
)

print("\nInvestigation completed.")
