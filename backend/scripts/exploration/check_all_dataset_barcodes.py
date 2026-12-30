
import pandas as pd

DATASETS = {
    "Sales": {
        "path": "data/raw/sales/sales.xlsx",
        "barcode": "Barcode",
        "design": "Design",
        "color": "Color",
        "product": "finalproduct",
    },
    "Inventory Inward": {
        "path": "data/raw/inventory_inward/inward.xlsx",
        "barcode": "Barcode",
        "design": "Design",
        "color": "Color",
        "product": "Final Product",
    },
    "Supplier Returns": {
        "path": "data/raw/supplier_returns/supplier_return.xlsx",
        "barcode": None,
    },
    "Designer Customer Returns": {
        "path": "data/raw/customer_returns/designer/cs_designer.xlsx",
        "barcode": "Barcode",
        "design": "Design",
        "color": "Color",
        "product": "Final_Product",
    },
    "Silk Customer Returns": {
        "path": "data/raw/customer_returns/silk/cs_silk.xlsx",
        "barcode": None,
    },
}


def clean(series):
    return (
        series.astype("string")
        .str.strip()
        .replace("", pd.NA)
    )


def normalize(series):
    return clean(series).str.casefold()


print("=" * 70)
print("COMPLETE DATASET BARCODE INVESTIGATION")
print("=" * 70)

datasets = {}
barcode_sources = {}

# Step 1: Inspect barcode availability in every dataset.
for name, config in DATASETS.items():

    df = pd.read_excel(config["path"], engine="openpyxl")
    datasets[name] = df

    barcode_col = config["barcode"]

    print(f"\n{name}")
    print("Total rows:", len(df))

    if not barcode_col or barcode_col not in df.columns:
        print("Barcode column: NOT AVAILABLE")
        continue

    barcode = clean(df[barcode_col])

    print("Barcode column: AVAILABLE")
    print("Missing barcodes:", int(barcode.isna().sum()))
    print("Non-missing barcodes:", int(barcode.notna().sum()))
    print("Unique barcodes:", int(barcode.nunique()))

    barcode_sources[name] = df


# Step 2: Identify the five missing-barcode transfer records.
inventory = datasets["Inventory Inward"]

supplier = normalize(inventory["Supplier"])
branch = normalize(inventory["Branch"])

store_names = set(branch.dropna().unique())

transfer_candidates = inventory[
    supplier.isin(store_names) & (supplier != branch)
].copy()

missing = transfer_candidates[
    clean(transfer_candidates["Barcode"]).isna()
].copy()

print("\n" + "=" * 70)
print("MISSING TRANSFER BARCODE CROSS-REFERENCE")
print("=" * 70)

print("Missing transfer records:", len(missing))

# Step 3: Match against every dataset containing barcodes.
for name, config in DATASETS.items():

    barcode_col = config["barcode"]

    if not barcode_col or name not in barcode_sources:
        continue

    df = barcode_sources[name]

    design_col = config.get("design")
    color_col = config.get("color")
    product_col = config.get("product")

    required = [design_col, color_col, product_col, barcode_col]

    if not all(col in df.columns for col in required):
        print(f"\n{name}: Required matching columns unavailable")
        continue

    # Build a separate comparison table to avoid merge suffix problems.
    reference = pd.DataFrame({
        "design": normalize(df[design_col]),
        "color": normalize(df[color_col]),
        "product": normalize(df[product_col]),
        "barcode": clean(df[barcode_col]),
    }).dropna()

    reference = reference.drop_duplicates()

    print(f"\nMatching against {name}")

    matched_records = 0
    ambiguous_records = 0
    unmatched_records = 0
    candidate_barcodes = set()

    for _, row in missing.iterrows():

        design = normalize(
            pd.Series([row["Design"]])
        ).iloc[0]

        color = normalize(
            pd.Series([row["Color"]])
        ).iloc[0]

        product = normalize(
            pd.Series([row["Final Product"]])
        ).iloc[0]

        matches = reference[
            (reference["design"] == design)
            & (reference["color"] == color)
            & (reference["product"] == product)
        ]

        barcodes = set(matches["barcode"].dropna())

        if len(barcodes) == 0:
            unmatched_records += 1
        elif len(barcodes) == 1:
            matched_records += 1
            candidate_barcodes.update(barcodes)
        else:
            ambiguous_records += 1
            candidate_barcodes.update(barcodes)

    print("Unique matching records:", matched_records)
    print("Ambiguous matching records:", ambiguous_records)
    print("Unmatched records:", unmatched_records)
    print("Distinct candidate barcodes:", len(candidate_barcodes))


print("\n" + "=" * 70)
print("COMPLETE BARCODE INVESTIGATION FINISHED")
print("=" * 70)
