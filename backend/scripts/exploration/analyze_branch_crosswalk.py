
import pandas as pd

FILES = {
    "Sales": ("data/raw/sales/sales.xlsx", ["branchid"]),
    "Inventory": (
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

branch_labels = {}
id_labels = {}
for_labels = {}

def anonymize(value, mapping, prefix):
    if pd.isna(value) or not str(value).strip():
        return "MISSING"

    normalized = str(value).strip().casefold()

    if normalized not in mapping:
        mapping[normalized] = f"{prefix}{len(mapping) + 1:03d}"

    return mapping[normalized]


print("=" * 65)
print("ANONYMIZED BRANCH CROSSWALK")
print("=" * 65)

for dataset, (path, columns) in FILES.items():
    df = pd.read_excel(path, engine="openpyxl")

    print(f"\n{dataset}")

    for column in columns:
        if column not in df.columns:
            continue

        if column == "branchid":
            mapping, prefix = id_labels, "ID"
        elif column == "ForBranch":
            mapping, prefix = for_labels, "FOR"
        else:
            mapping, prefix = branch_labels, "BR"

        labels = df[column].map(
            lambda x: anonymize(x, mapping, prefix)
        )

        print(f"\n{column} frequency:")
        print(labels.value_counts(dropna=False).to_string())

# Compare branch names with ForBranch in Inventory.
df = pd.read_excel(
    FILES["Inventory"][0],
    engine="openpyxl"
)

print("\nInventory Branch vs ForBranch:")
if "Branch" in df.columns and "ForBranch" in df.columns:
    crosswalk = pd.DataFrame({
        "Branch": df["Branch"].map(
            lambda x: anonymize(x, branch_labels, "BR")
        ),
        "ForBranch": df["ForBranch"].map(
            lambda x: anonymize(x, for_labels, "FOR")
        ),
    })

    print(pd.crosstab(
        crosswalk["Branch"],
        crosswalk["ForBranch"]
    ).to_string())

print("\nCrosswalk investigation completed.")
