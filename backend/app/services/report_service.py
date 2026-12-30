from io import BytesIO
from typing import Any, Dict, List

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils.dataframe import dataframe_to_rows
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session

from app.services.ai_service import generate_executive_summary
from app.services.data_store import records_clean, store


DATASET_LABELS = {
    "sales": "Sales Transactions",
    "stock": "Stock & Valuation",
    "products": "Product Catalogue",
    "suppliers": "Supplier Scorecard",
    "payments": "Payment Schedules",
    "liquidation": "Liquidation Plan",
    "transfers": "Stock Transfers",
    "orders": "Supplier Orders",
    "forecast": "Demand Forecast (30d)",
}


def get_dataset_df(dataset: str, db: Session | None = None) -> pd.DataFrame:
    ds = dataset.lower().strip()
    if ds == "sales":
        return store.sales().head(5000)
    if ds == "stock":
        return store.stock()
    if ds == "products":
        return store.products(db)
    if ds == "suppliers":
        return store.suppliers(db)
    if ds == "payments":
        return store.payments(db)
    if ds == "liquidation":
        return store.liquidation(db)
    if ds == "transfers":
        return store.transfers()
    if ds == "orders":
        return store.supplier_orders()
    if ds == "forecast":
        f = store.forecast_daily()
        if f.empty:
            return f
        min_d = f["date"].min()
        f30 = f[f["date"] <= min_d + pd.Timedelta(days=29)]
        return f30.groupby(["store", "product", "category", "sub_category", "supplier"], as_index=False).agg(
            forecast_qty=("forecast_qty", "sum"),
            forecast_revenue=("forecast_revenue", "sum"),
        ).round(2)
    return pd.DataFrame()


def build_custom_report(dataset: str, columns: List[str], filters: Dict[str, Any], limit: int, db: Session) -> Dict[str, Any]:
    df = get_dataset_df(dataset, db)
    if df.empty:
        return {"dataset": dataset, "columns": [], "total_rows": 0, "rows": []}

    # Apply simple equality/substring filters
    for k, v in (filters or {}).items():
        if v is None or v == "" or k not in df.columns:
            continue
        if isinstance(v, str):
            df = df[df[k].astype(str).str.contains(v, case=False, na=False)]
        else:
            df = df[df[k] == v]

    valid_cols = [c for c in columns if c in df.columns] if columns else list(df.columns)
    total = len(df)
    sliced = df[valid_cols].head(max(1, min(limit, 2000)))
    return {
        "dataset": dataset,
        "available_columns": list(df.columns),
        "columns": valid_cols,
        "total_rows": int(total),
        "rows": records_clean(sliced),
    }


def _style_sheet(ws, title: str):
    header_fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, size=10)
    ws.freeze_panes = "A2"
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")
    for col in ws.columns:
        max_len = 0
        col_letter = col[0].column_letter
        for cell in col[:100]:
            val = "" if cell.value is None else str(cell.value)
            max_len = max(max_len, len(val))
        ws.column_dimensions[col_letter].width = min(40, max(12, max_len + 3))
    ws.title = title[:31]


def export_excel_report(db: Session, dataset: str | None = None, columns: List[str] | None = None) -> bytes:
    wb = Workbook()
    ws_summary = wb.active
    ws_summary.title = "Executive Summary"

    summary_data = generate_executive_summary(db)
    ws_summary.append(["SNUSHA Retail Intelligence — Executive Report"])
    ws_summary.append(["Plain-Language Summary", summary_data["summary_text"]])
    ws_summary.append([])
    ws_summary.append(["Metric", "Value"])
    for k, v in summary_data["kpis"].items():
        ws_summary.append([k, v])
    ws_summary["A1"].font = Font(bold=True, size=14, color="1E293B")
    ws_summary.column_dimensions["A"].width = 32
    ws_summary.column_dimensions["B"].width = 90

    if dataset:
        targets = [(DATASET_LABELS.get(dataset, dataset), get_dataset_df(dataset, db))]
    else:
        targets = [
            ("Stock & Valuation", store.stock().head(1000)),
            ("Liquidation Plan", store.liquidation(db).head(1000)),
            ("Supplier Scorecard", store.suppliers(db).head(500)),
            ("Stock Transfers", store.transfers().head(500)),
            ("Supplier Orders", store.supplier_orders().head(500)),
            ("Payments", store.payments(db).head(1000)),
            ("Product Catalogue", store.products(db).head(500)),
        ]

    for title, df in targets:
        if df.empty:
            continue
        use_df = df.copy()
        if dataset and columns:
            keep = [c for c in columns if c in use_df.columns]
            if keep:
                use_df = use_df[keep]
        for col in use_df.columns:
            if pd.api.types.is_datetime64_any_dtype(use_df[col]):
                use_df[col] = use_df[col].dt.strftime("%Y-%m-%d")
        ws = wb.create_sheet(title=title[:31])
        for row in dataframe_to_rows(use_df, index=False, header=True):
            ws.append(row)
        _style_sheet(ws, title)

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.getvalue()


def export_pdf_report(db: Session) -> bytes:
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=landscape(A4),
        leftMargin=28,
        rightMargin=28,
        topMargin=28,
        bottomMargin=28,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "SnushaTitle",
        parent=styles["Heading1"],
        fontSize=18,
        textColor=colors.HexColor("#0F172A"),
        spaceAfter=6,
    )
    sub_style = ParagraphStyle(
        "SnushaSub",
        parent=styles["Normal"],
        fontSize=10,
        textColor=colors.HexColor("#475569"),
        spaceAfter=14,
    )
    h2_style = ParagraphStyle(
        "SnushaH2",
        parent=styles["Heading2"],
        fontSize=12,
        textColor=colors.HexColor("#1E293B"),
        spaceBefore=12,
        spaceAfter=6,
    )

    exec_data = generate_executive_summary(db)
    elements = [
        Paragraph("SNUSHA Retail Intelligence — Executive Report", title_style),
        Paragraph("Forecasting, Stock Transfers, Supplier Scorecard, Payment Timing &amp; Tiered Liquidation Rules", sub_style),
        Paragraph(exec_data["summary_text"], styles["Normal"]),
        Spacer(1, 10),
    ]

    # KPI table
    kpi_rows = [["Metric", "Value"]]
    for k, v in exec_data["kpis"].items():
        kpi_rows.append([str(k), str(v)])
    kpi_tbl = Table(kpi_rows, colWidths=[220, 200])
    kpi_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E293B")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("PADDING", (0, 0), (-1, -1), 5),
    ]))
    elements.append(Paragraph("Key Performance Indicators", h2_style))
    elements.append(kpi_tbl)

    # Top Liquidation items
    liq = store.liquidation(db)
    if not liq.empty:
        elements.append(Paragraph("Top Aged Inventory &amp; Liquidation Targets", h2_style))
        cols = ["store", "product", "stock_on_hand", "stock_age_months", "age_bucket", "target_margin_pct", "suggested_liquidation_price", "approval_status"]
        headers = ["Store", "Product", "Units", "Age (mo)", "Bucket", "Target Margin %", "Suggested Price", "Approval"]
        rows = [headers]
        for _, r in liq.head(10).iterrows():
            rows.append([
                str(r["store"]),
                str(r["product"])[:28],
                f"{int(r['stock_on_hand'])}",
                f"{r['stock_age_months']}",
                str(r["age_bucket"]),
                f"{r['target_margin_pct']}%",
                f"Rs {r['suggested_liquidation_price']:,.0f}",
                str(r["approval_status"]),
            ])
        tbl = Table(rows, repeatRows=1)
        tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#334155")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
            ("FONTSIZE", (0, 0), (-1, -1), 7.5),
            ("PADDING", (0, 0), (-1, -1), 4),
        ]))
        elements.append(tbl)

    # Top Suppliers
    sup = store.suppliers(db)
    if not sup.empty:
        elements.append(Paragraph("Top Supplier Scorecards (30% On-Time · 30% Quality · 25% Sell-Through · 15% Margin)", h2_style))
        rows = [["Supplier", "City", "Score", "Return %", "Sell-Through %", "Credit Days", "Action"]]
        for _, r in sup.head(10).iterrows():
            rows.append([
                str(r["supplier"])[:26],
                str(r["city"]),
                f"{r['supplier_score']}",
                f"{r['return_rate_pct']}%",
                f"{r['sell_through_pct']}%",
                f"{int(r['credit_days'])}",
                str(r["recommendation"]),
            ])
        tbl = Table(rows, repeatRows=1)
        tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#334155")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
            ("FONTSIZE", (0, 0), (-1, -1), 7.5),
            ("PADDING", (0, 0), (-1, -1), 4),
        ]))
        elements.append(tbl)

    doc.build(elements)
    buf.seek(0)
    return buf.getvalue()
