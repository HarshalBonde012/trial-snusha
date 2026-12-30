
from pathlib import Path
import pandas as pd

RAW_DIR = Path("data/raw")

FILES = {
    "Sales": RAW_DIR / "sales" / "sales.xlsx",
    "Inventory Inward": RAW_DIR / "inventory_inward" / "inward.xlsx",
    "Supplier Returns": RAW_DIR / "supplier_returns" / "supplier_return.xlsx",
    "Customer Returns - Designer": RAW_DIR / "customer_returns" / "designer" / "cs_designer.xlsx",
    "Customer Returns - Silk": RAW_DIR / "customer_returns" / "silk" / "cs_silk.xlsx",
}

DATE_KEYWORDS = ("date", "day", "time")


def inspect_file(dataset_name, file_path):
    print("\n" + "=" * 75)
    print(f"DATASET: {dataset_name}")
    print("=" * 75)

    if not file_path.exists():
        print("STATUS: FILE NOT FOUND")
        return

    try:
        excel = pd.ExcelFile(file_path)
        print(f"File: {file_path}")
        print(f"Sheets: {excel.sheet_names}")

        for sheet_name in excel.sheet_names:
            df = pd.read_excel(
                file_path,
                sheet_name=sheet_name,
                engine="openpyxl"
            )

            print(f"\nSheet: {sheet_name}")
            print(f"Rows: {len(df):,}")
            print(f"Columns: {len(df.columns)}")

            columns = [str(col) for col in df.columns]
            print("Column names:")
            for column in columns:
                print(f"  - {column}")

            duplicates = df.columns[df.columns.duplicated()].tolist()
            print(f"Duplicate column names: {duplicates}")

            date_columns = [
                col for col in df.columns
                if any(word in str(col).lower() for word in DATE_KEYWORDS)
            ]

            for col in date_columns:
                dates = pd.to_datetime(df[col], errors="coerce").dropna()

                if not dates.empty:
                    print(
                        f"Date range ({col}): "
                        f"{dates.min().date()} to {dates.max().date()}"
                    )

    except Exception as error:
        print(f"INSPECTION ERROR: {type(error).__name__}: {error}")


if __name__ == "__main__":
    print("SNUSHA - D0 RAW DATA METADATA INSPECTION")

    for name, path in FILES.items():
        inspect_file(name, path)

    print("\nMETADATA INSPECTION COMPLETED.")
