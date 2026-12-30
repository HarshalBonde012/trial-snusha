
import pandas as pd

PATH = "data/raw/sales/sales.xlsx"
OUTPUT = "backend/product_mapping_conflict_summary.xlsx"

df = pd.read_excel(
    PATH,
    usecols=[
        "SKU", "Barcode", "BillDate",
        "Itemname", "Design", "Color", "ItemSize"
    ],
    engine="openpyxl"
)

def clean(s):
    return s.astype("string").str.strip().replace("", pd.NA)

for col in ["SKU", "Barcode", "Itemname", "Design", "Color", "ItemSize"]:
    df[col] = clean(df[col])

df["BillDate"] = pd.to_datetime(df["BillDate"], errors="coerce")
df = df.dropna(subset=["SKU", "Barcode"])

attributes = ["Itemname", "Design", "Color", "ItemSize"]

def summarize(group_col, other_col):
    rows = []

    for identifier, group in df.groupby(group_col):
        unique_other = group[other_col].dropna().unique()

        if len(unique_other) <= 1:
            continue

        record = {
            group_col: identifier,
            "Transaction_Rows": len(group),
            "Distinct_Other_IDs": len(unique_other),
            "Other_IDs": " | ".join(map(str, unique_other)),
            "First_Seen": group["BillDate"].min(),
            "Last_Seen": group["BillDate"].max()
        }

        for col in attributes:
            values = group[col].dropna().unique()
            record[f"{col}_Count"] = len(values)
            record[f"{col}_Values"] = " | ".join(map(str, values))

        rows.append(record)

    return pd.DataFrame(rows)

barcode_report = summarize("Barcode", "SKU")
sku_report = summarize("SKU", "Barcode")

with pd.ExcelWriter(OUTPUT, engine="openpyxl") as writer:
    barcode_report.to_excel(
        writer, sheet_name="Barcode to Multiple SKUs", index=False
    )
    sku_report.to_excel(
        writer, sheet_name="SKU to Multiple Barcodes", index=False
    )

print("Report created:", OUTPUT)
print("Barcode conflicts:", len(barcode_report))
print("SKU conflicts:", len(sku_report))
print("Total conflicting records:", len(barcode_report) + len(sku_report))
