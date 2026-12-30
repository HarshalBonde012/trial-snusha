
import pandas as pd

DATASETS = {
    "Sales": ("data/raw/sales/sales.xlsx", ["branchid"]),
    "Inventory Inward": (
        "data/raw/inventory_inward/inward.xlsx",
        ["Branch", "ForBranch"]
    ),
    "Supplier Returns": (
        "data/raw/supplier_returns/supplier_return.xlsx",
        ["Branch", "branchid"]
    ),
    "Designer Returns": (
        "data/raw/customer_returns/designer/cs_designer.xlsx",
        ["Branch"]
    ),
    "Silk Returns": (
        "data/raw/customer_returns/silk/cs_silk.xlsx",
        ["Branch", "branchid"]
    ),
}

print("=" * 65)
print("BRANCH MAPPING INVESTIGATION")
print("=" * 65)

for dataset_name, (path, columns) in DATASETS.items():
    df = pd.read_excel(path, engine="openpyxl")

    print(f"\n{dataset_name}")

    for column in columns:
        if column not in df.columns:
            print(f"{column}: COLUMN NOT FOUND")
            continue

        values = df[column].dropna().astype("string").str.strip()
        print(
            f"{column}: "
            f"{values.nunique()} unique values, "
            f"{values.isna().sum()} missing after normalization"
        )

print("\nBranch investigation completed.")
