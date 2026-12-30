
import pandas as pd

PATH = "data/raw/sales/sales.xlsx"

df = pd.read_excel(PATH, engine="openpyxl")

candidate_columns = [
    "Company",
    "branchid",
    "BillNo",
    "EmpId",
    "Supplier",
    "Departments",
    "Section",
]

print("=" * 65)
print("SALES BRANCH CANDIDATE INVESTIGATION")
print("=" * 65)

for column in candidate_columns:
    if column not in df.columns:
        continue

    values = df[column].dropna().astype("string").str.strip()

    print(f"\nColumn: {column}")
    print("Unique values:", values.nunique())
    print("Missing values:", df[column].isna().sum())

    if column in ["Company", "branchid"]:
        print("Rows per value:")
        print(values.value_counts().to_string())

print("\nSales branch candidate investigation completed.")
