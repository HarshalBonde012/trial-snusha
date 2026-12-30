
from pathlib import Path
import pandas as pd

RAW_DIR = Path("data/raw")
REPORT_DIR = Path("reports/data_quality")

DATASETS = {
    "sales": RAW_DIR / "sales/sales.xlsx",
    "inventory_inward": RAW_DIR / "inventory_inward/inward.xlsx",
    "supplier_returns": RAW_DIR / "supplier_returns/supplier_return.xlsx",
    "customer_returns_designer": RAW_DIR / "customer_returns/designer/cs_designer.xlsx",
    "customer_returns_silk": RAW_DIR / "customer_returns/silk/cs_silk.xlsx",
}

DATE_COLUMNS = {
    "sales": ["BillDate"],
    "inventory_inward": ["Inward Date", "InvDate"],
    "supplier_returns": ["Date", "LR Date"],
    "customer_returns_designer": ["RMemoDate"],
    "customer_returns_silk": ["RMemoDate", "BillDate", "RedeemDate"],
}


def profile_dataset(name, file_path):
    print("\n" + "=" * 70)
    print(f"PROFILING: {name.upper()}")
    print("=" * 70)

    if not file_path.exists():
        print("ERROR: File not found.")
        return [], []

    df = pd.read_excel(file_path, engine="openpyxl")

    # Identify fully empty rows and columns.
    empty_rows = int(df.isna().all(axis=1).sum())
    empty_columns = [
        str(col) for col in df.columns
        if df[col].isna().all()
    ]

    # Treat whitespace-only strings as missing for profiling.
    missing_counts = (
        df.replace(r"^\s*$", pd.NA, regex=True)
        .isna()
        .sum()
    )

    duplicate_rows = int(df.duplicated().sum())

    print(f"Total rows: {len(df):,}")
    print(f"Total columns: {len(df.columns)}")
    print(f"Completely empty rows: {empty_rows:,}")
    print(f"Completely empty columns: {len(empty_columns)}")
    print(f"Duplicate rows: {duplicate_rows:,}")

    if empty_columns:
        print("Empty columns:", empty_columns)

    # Column-level quality report.
    column_reports = []

    for col in df.columns:
        series = df[col]
        missing = int(missing_counts[col])

        column_reports.append({
            "dataset": name,
            "column": str(col),
            "data_type": str(series.dtype),
            "total_rows": len(df),
            "missing_values": missing,
            "missing_percentage": (
                round(missing / len(df) * 100, 2)
                if len(df) else 0
            ),
            "unique_values": int(series.nunique(dropna=True)),
        })

    # Date validation: count values that cannot be parsed.
    date_reports = []

    for col in DATE_COLUMNS.get(name, []):
        if col not in df.columns:
            continue

        values = df[col].replace(r"^\s*$", pd.NA, regex=True)
        parsed = pd.to_datetime(values, errors="coerce")

        invalid = int((values.notna() & parsed.isna()).sum())

        valid_dates = parsed.dropna()

        date_reports.append({
            "dataset": name,
            "column": col,
            "invalid_dates": invalid,
            "valid_dates": len(valid_dates),
            "minimum_date": (
                str(valid_dates.min().date())
                if not valid_dates.empty else None
            ),
            "maximum_date": (
                str(valid_dates.max().date())
                if not valid_dates.empty else None
            ),
        })

        print(
            f"Date column '{col}': "
            f"{len(valid_dates)} valid, {invalid} invalid"
        )

    # Dataset-level summary.
    summary = {
        "dataset": name,
        "file": str(file_path),
        "total_rows": len(df),
        "total_columns": len(df.columns),
        "empty_rows": empty_rows,
        "empty_columns": len(empty_columns),
        "duplicate_rows": duplicate_rows,
        "total_missing_cells": int(missing_counts.sum()),
    }

    print(f"Missing cells: {summary['total_missing_cells']:,}")
    print("Profiling completed.")

    return column_reports, date_reports, summary


def main():
    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    all_columns = []
    all_dates = []
    all_summaries = []

    for name, file_path in DATASETS.items():
        columns, dates, summary = profile_dataset(name, file_path)

        all_columns.extend(columns)
        all_dates.extend(dates)

        if summary:
            all_summaries.append(summary)

    pd.DataFrame(all_summaries).to_csv(
        REPORT_DIR / "dataset_summary.csv",
        index=False
    )

    pd.DataFrame(all_columns).to_csv(
        REPORT_DIR / "column_quality.csv",
        index=False
    )

    pd.DataFrame(all_dates).to_csv(
        REPORT_DIR / "date_quality.csv",
        index=False
    )

    print("\n" + "=" * 70)
    print("D0 DATA QUALITY PROFILING COMPLETED")
    print("=" * 70)
    print(f"Reports saved in: {REPORT_DIR.resolve()}")
    print("1. dataset_summary.csv")
    print("2. column_quality.csv")
    print("3. date_quality.csv")


if __name__ == "__main__":
    main()
