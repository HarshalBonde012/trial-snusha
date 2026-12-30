import pandas as pd

INVENTORY_PATH = "data/raw/inventory_inward/inward.xlsx"
SALES_PATH = "data/raw/sales/sales.xlsx"

def clean(s):
    return s.astype("string").str.strip().replace("", pd.NA)

def normalize(s):
    return clean(s).str.casefold()

inventory = pd.read_excel(INVENTORY_PATH, engine="openpyxl")
sales = pd.read_excel(SALES_PATH, engine="openpyxl")

supplier = normalize(inventory["Supplier"])
branch = normalize(inventory["Branch"])

store_names = set(branch.dropna().unique())

transfers = inventory[
    supplier.isin(store_names) & (supplier != branch)
].copy()

missing = transfers[clean(transfers["Barcode"]).isna()]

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
    "sku": clean(sales["SKU"]),
}).dropna(subset=["design", "color", "product", "barcode"])

candidate_details = []

for _, row in missing.iterrows():

    design = normalize(pd.Series([row["Design"]])).iloc[0]
    color = normalize(pd.Series([row["Color"]])).iloc[0]
    product = normalize(pd.Series([row["Final Product"]])).iloc[0]

    matches = inventory_ref[
        (inventory_ref["design"] == design)
        & (inventory_ref["color"] == color)
        & (inventory_ref["product"] == product)
    ]

    for barcode in matches["barcode"].unique():
        candidate_details.append({
            "Design": row["Design"],
            "Color": row["Color"],
            "Product": row["Final Product"],
            "Candidate_Barcode": barcode,
            "Transfer_Branch": row["Branch"],
            "Transfer_Supplier": row["Supplier"]
        })

candidates = pd.DataFrame(candidate_details).drop_duplicates()

print("\n" + "=" * 70)
print("DETAILED CANDIDATE BARCODE MAPPING")
print("=" * 70)

if candidates.empty:
    print("No candidates found.")
else:
    for _, candidate in candidates.iterrows():

        barcode = candidate["Candidate_Barcode"]

        matched = sales_ref[
            sales_ref["barcode"] == barcode
        ]

        skus = matched["sku"].dropna().unique().tolist()

        print("\nCandidate Barcode:", barcode)
        print("Design:", candidate["Design"])
        print("Color:", candidate["Color"])
        print("Product:", candidate["Product"])
        print("Transfer Branch:", candidate["Transfer_Branch"])
        print("Transfer Supplier:", candidate["Transfer_Supplier"])
        print("Found in Sales:", not matched.empty)
        print("Unique SKUs:", skus)
        print("SKU count:", len(skus))

        if len(skus) == 1:
            print("STATUS: SINGLE SKU")
        elif len(skus) > 1:
            print("STATUS: MULTIPLE SKUs")
        elif matched.empty:
            print("STATUS: NO SALES BARCODE")
        else:
            print("STATUS: SALES RECORDS WITHOUT SKU")

print("\nDetailed candidate inspection completed.")
