from pathlib import Path
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

BASE_DIR = Path(__file__).resolve().parents[2]
OUT_PATH = BASE_DIR / "docs" / "SNUSHA_Required_Datasets_and_Schemas.pdf"

DARK = colors.HexColor("#0F172A")
SLATE = colors.HexColor("#334155")
MUTED = colors.HexColor("#64748B")
ACCENT = colors.HexColor("#4F46E5")
ACCENT_SOFT = colors.HexColor("#EEF2FF")
BORDER = colors.HexColor("#CBD5E1")
ROW_ALT = colors.HexColor("#F8FAFC")
GREEN = colors.HexColor("#059669")
AMBER = colors.HexColor("#D97706")


def build_pdf():
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(OUT_PATH),
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title="SNUSHA Required Datasets and Schemas",
        author="SNUSHA Retail Intelligence",
    )

    styles = getSampleStyleSheet()
    s_kicker = ParagraphStyle(
        "Kicker",
        parent=styles["Normal"],
        fontSize=8.5,
        textColor=ACCENT,
        fontName="Helvetica-Bold",
        spaceAfter=4,
    )
    s_title = ParagraphStyle(
        "Title",
        parent=styles["Heading1"],
        fontSize=20,
        leading=24,
        textColor=DARK,
        fontName="Helvetica-Bold",
        spaceAfter=4,
    )
    s_subtitle = ParagraphStyle(
        "Subtitle",
        parent=styles["Normal"],
        fontSize=10,
        leading=14,
        textColor=MUTED,
        spaceAfter=10,
    )
    s_h2 = ParagraphStyle(
        "H2",
        parent=styles["Heading2"],
        fontSize=12.5,
        leading=16,
        textColor=DARK,
        fontName="Helvetica-Bold",
        spaceBefore=12,
        spaceAfter=4,
    )
    s_h3 = ParagraphStyle(
        "H3",
        parent=styles["Heading3"],
        fontSize=10.5,
        leading=14,
        textColor=ACCENT,
        fontName="Helvetica-Bold",
        spaceBefore=10,
        spaceAfter=3,
    )
    s_body = ParagraphStyle(
        "Body",
        parent=styles["Normal"],
        fontSize=8.8,
        leading=12.5,
        textColor=SLATE,
        spaceAfter=5,
    )
    s_cell = ParagraphStyle(
        "Cell",
        parent=styles["Normal"],
        fontSize=7.8,
        leading=10,
        textColor=DARK,
    )
    s_cell_bold = ParagraphStyle(
        "CellBold",
        parent=s_cell,
        fontName="Helvetica-Bold",
    )
    s_head = ParagraphStyle(
        "Head",
        parent=styles["Normal"],
        fontSize=7.8,
        leading=10,
        textColor=colors.white,
        fontName="Helvetica-Bold",
    )

    def make_table(headers, rows, col_widths):
        data = [[Paragraph(h, s_head) for h in headers]]
        for r in rows:
            data.append([
                Paragraph(str(val), s_cell_bold if idx == 0 else s_cell)
                for idx, val in enumerate(r)
            ])
        t = Table(data, colWidths=col_widths, repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), DARK),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, ROW_ALT]),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))
        return t

    def header_footer(canvas, doc_obj):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(MUTED)
        canvas.drawString(16 * mm, 9 * mm, "SNUSHA Retail Intelligence — Required Datasets & Schemas Specification")
        canvas.drawRightString(A4[0] - 16 * mm, 9 * mm, f"Page {doc_obj.page}")
        canvas.restoreState()

    story = []

    # Cover / Header
    story.append(Paragraph("DATA ENGINEERING SPECIFICATION", s_kicker))
    story.append(Paragraph("SNUSHA: Required Datasets &amp; Data Schemas", s_title))
    story.append(Paragraph(
        "Complete reference of all Excel input datasets required by the SNUSHA D0 → D4 pipeline, "
        "canonical field schemas, auto-mapped raw column aliases, and data quality rules. "
        "Generated directly from the SNUSHA backend codebase.",
        s_subtitle,
    ))
    story.append(HRFlowable(width="100%", thickness=1.5, color=ACCENT, spaceAfter=10))

    # Overview Summary Box
    story.append(Paragraph("1. Dataset Inventory Overview", s_h2))
    story.append(Paragraph(
        "SNUSHA supports <b>8 Excel (.xlsx) datasets</b>: <b>2 core required</b> datasets, "
        "<b>3 strongly recommended</b> return datasets (already present in your project), and "
        "<b>3 optional override</b> master files that can be uploaded anytime from the <i>Upload &amp; Pipeline</i> tab. "
        "When optional files are omitted, SNUSHA automatically derives stock, product attributes, and supplier cities from transaction data.",
        s_body,
    ))

    overview_rows = [
        ["1. Sales", "Required", "data/raw/sales/sales.xlsx", "Demand forecasting, trends, revenue, gross margin"],
        ["2. Inventory Inward", "Required", "data/raw/inventory_inward/inward.xlsx", "Stock estimation, unit cost, age, payment due dates"],
        ["3. Supplier Returns", "Recommended", "data/raw/supplier_returns/supplier_return.xlsx", "Supplier quality score &amp; city enrichment (44+ cities)"],
        ["4. Customer Returns (Designer)", "Recommended", "data/raw/customer_returns/designer/cs_designer.xlsx", "Barcode-level returns subtracted from sales / added to stock"],
        ["5. Customer Returns (Silk)", "Recommended", "data/raw/customer_returns/silk/cs_silk.xlsx", "Memo-level customer returns for SNUSHA main store"],
        ["6. Stock on Hand", "Optional", "data/uploads/stock.xlsx", "Replaces estimated stock with exact physical counts"],
        ["7. Product Master", "Optional", "data/uploads/product.xlsx", "Adds product picture URLs, clean category/colour/theme"],
        ["8. Supplier Master", "Optional", "data/uploads/supplier.xlsx", "Overrides supplier city, credit days &amp; lead time days"],
    ]
    story.append(make_table(
        ["Dataset", "Requirement", "Default / Upload Path", "Primary Use in SNUSHA"],
        overview_rows,
        [35 * mm, 24 * mm, 72 * mm, 47 * mm],
    ))

    story.append(Spacer(1, 8))
    story.append(Paragraph("2. Pipeline Mapping Summary (D0 → D4)", s_h2))
    pipe_rows = [
        ["D0 (Raw Load)", "data/processed/d0_raw/*.parquet", "Exact snapshot of each uploaded Excel sheet without modification."],
        ["D1 (Schema Map)", "data/processed/d1_schema_mapped/", "Auto-maps raw headers to canonical fields listed in Section 3 (JSON + Parquet)."],
        ["D2 (Cleaned)", "data/processed/d2_cleaned/", "Normalized stores, dates, charge/transfer flags, unified Product &amp; Supplier masters."],
        ["D3 (Analytics)", "data/processed/d3_analytics/", "Stock valuation, liquidation tiers, supplier scorecard (30/30/25/15), payment due dates."],
        ["D4 (ML &amp; Actions)", "data/processed/d4_ml_ready/", "Store × product forecasts (10d/30d/90d/1y), stock transfers &amp; supplier order plans."],
    ]
    story.append(make_table(
        ["Stage", "Storage Location", "Output Description"],
        pipe_rows,
        [30 * mm, 55 * mm, 93 * mm],
    ))

    story.append(PageBreak())
    story.append(Paragraph("3. Detailed Schemas by Dataset", s_h2))
    story.append(Paragraph(
        "The D1 auto-mapper matches column headers case-insensitively. Any column matching one of the "
        "<b>Accepted Raw Column Aliases</b> is mapped automatically to its canonical field name.",
        s_body,
    ))

    datasets = [
        (
            "3.1 Sales Dataset — sales.xlsx (Required)",
            "Granularity: One row per bill line item (store × bill × product/barcode). "
            "Recommendation: At least 2 years of history for reliable 1-year forecasts. "
            "Note: Use <i>Company</i> (not <i>branchid</i>) when multi-store exports share branchid=1.",
            [
                ["store", "Company, Branch, Store, branchname", "String", "Yes", "Normalized to SNUSHA / SNUSHA DESIGNER"],
                ["bill_no", "BillNo, Bill No, InvoiceNo", "String", "Yes", "Sales invoice / bill number"],
                ["date", "BillDate, Date, SaleDate", "Date", "Yes", "Transaction date (e.g., YYYY-MM-DD or DD/MMM/YYYY)"],
                ["product", "finalproduct, Final Product, Product, SKU", "String", "Yes", "Primary product line identifier"],
                ["sku", "SKU, finalproduct, Product", "String", "No", "SKU code if distinct from product"],
                ["barcode", "Barcode", "String", "No", "Item barcode (unique piece/variant)"],
                ["category", "Departments, Department, Category", "String", "Yes", "Top-level grouping (e.g., SAREE, READYMADE)"],
                ["sub_category", "Section, SubCategory, Sub-category", "String", "No", "Second-level grouping"],
                ["item", "Item, Itemname", "String", "No", "Descriptive item label"],
                ["color", "Color, Colour", "String", "No", "Forecast group-by &amp; catalogue attribute"],
                ["theme", "Design, Theme", "String", "No", "Design / theme attribute"],
                ["supplier", "Supplier, Vendor", "String", "Yes", "Supplier name linked to sale"],
                ["qty", "Qty, Quantity", "Number", "Yes", "Units sold (≥ 0)"],
                ["selling_price", "Salling price, Selling Price, Sale Rate, Rate", "Float", "Yes", "Per-unit selling price (INR)"],
                ["mrp", "MRP", "Float", "No", "Maximum retail price (INR)"],
                ["unit_cost", "Pur.Rate, Purchase Rate, Cost, Unit Cost", "Float", "Yes", "Unit cost for gross margin calculation"],
                ["net_amt", "NetAmt, Amount, Total", "Float", "No", "Line net revenue (fallback: qty × selling_price)"],
            ],
        ),
        (
            "3.2 Inventory Inward Dataset — inward.xlsx (Required)",
            "Granularity: One row per inward stock receipt line. "
            "SNUSHA flags non-merchandise charges (e.g., freight/shopping charges) and inter-store transfers "
            "(where Supplier matches a store name) so they do not inflate stock or supplier metrics.",
            [
                ["store", "Branch, Store, Company", "String", "Yes", "Receiving store name"],
                ["for_branch", "ForBranch, For Branch", "String", "No", "Destination branch if specified"],
                ["supplier", "Supplier, Vendor", "String", "Yes", "Supplier name (or sending store for transfers)"],
                ["inward_no", "Inward No, InwardNo, DocNo", "String", "Yes", "Inward document ID (groups payment bills)"],
                ["inward_date", "Inward Date, InwardDate, Date", "Date", "Yes", "Used for stock age &amp; payment due date"],
                ["inv_date", "InvDate, Invoice Date", "Date", "No", "Supplier invoice date"],
                ["category", "Departments, Department, Category", "String", "Yes", "Product department / category"],
                ["sub_category", "Section, SubCategory, Sub-category", "String", "No", "Product section / sub-category"],
                ["item", "Item", "String", "No", "Item label"],
                ["product", "Final Product, finalproduct, Product", "String", "Yes", "Product line identifier"],
                ["color", "Color, Colour", "String", "No", "Colour variant"],
                ["theme", "Design, Theme", "String", "No", "Design / theme"],
                ["barcode", "Barcode", "String", "No", "Received item barcode"],
                ["qty", "Qty, Quantity", "Number", "Yes", "Units received (≥ 0)"],
                ["unit_cost", "AfterDisPurRate, Purchase Rate, Cost, Unit Cost", "Float", "Yes", "Net unit cost (after discount preferred)"],
                ["purchase_rate", "Purchase Rate, Cost", "Float", "No", "Gross purchase rate before discount"],
                ["sale_rate", "Sale Rate, Selling Price", "Float", "No", "Planned selling rate"],
                ["mrp", "MRP", "Float", "No", "MRP at inward"],
            ],
        ),
        (
            "3.3 Supplier Returns Dataset — supplier_return.xlsx (Recommended)",
            "Granularity: One row per goods return receipt (GRR). "
            "Drives the Quality component (30%) of the Supplier Scorecard and provides Supplier → City mapping.",
            [
                ["store", "Branch, Store", "String", "Yes", "Store returning goods"],
                ["supplier", "Supplier, Vendor", "String", "Yes", "Supplier receiving returned goods"],
                ["city", "City", "String", "Recommended", "Maps supplier name to supplier city"],
                ["grr_no", "GRRNo, ReturnNo", "String", "Yes", "Return document number"],
                ["date", "Date", "Date", "Yes", "Return date"],
                ["qty", "TotalQty, Qty, Quantity", "Number", "Yes", "Units returned to supplier"],
                ["net_amt", "NetAmt, GrossAmt, Amount", "Float", "Yes", "Return value (INR)"],
                ["status", "Status", "String", "No", "Document status (e.g., A = Active, C = Cancelled)"],
                ["approve_status", "Approve Status, ApproveStatus", "String", "No", "Approval flag (Yes / No)"],
                ["remark", "Remark", "String", "No", "Return reason or note"],
            ],
        ),
        (
            "3.4 Customer Returns — Designer — cs_designer.xlsx (Recommended)",
            "Granularity: One row per returned item/barcode for SNUSHA DESIGNER. "
            "Added back to estimated stock at store × product level.",
            [
                ["store", "Branch, Store", "String", "Yes", "Normalized to SNUSHA DESIGNER"],
                ["memo_no", "RMemoNo", "String", "Yes", "Return memo number"],
                ["date", "RMemoDate, Date", "Date", "Yes", "Return date"],
                ["against_bill_no", "AgainstBillNo", "String", "No", "Original sales bill number"],
                ["product", "Final_Product, Final Product, Product", "String", "Yes", "Returned product line"],
                ["barcode", "Barcode", "String", "No", "Returned item barcode"],
                ["item", "Item", "String", "No", "Item label"],
                ["theme", "Design, Theme", "String", "No", "Design / theme"],
                ["color", "Color, Colour", "String", "No", "Colour"],
                ["qty", "Qty, Quantity", "Number", "Yes", "Returned units (≥ 0)"],
                ["amount", "Amt, Amount, Rate", "Float", "Yes", "Returned value (INR)"],
            ],
        ),
        (
            "3.5 Customer Returns — Silk — cs_silk.xlsx (Recommended)",
            "Granularity: One row per credit/return memo for SNUSHA main store.",
            [
                ["store", "Branch, Store", "String", "Yes", "Normalized to SNUSHA"],
                ["memo_no", "RMemoNo", "String", "Yes", "Return memo number"],
                ["date", "RMemoDate, Date", "Date", "Yes", "Return date"],
                ["against_bill_no", "AgainstBillNo", "String", "No", "Original sales bill number"],
                ["qty", "ReturnQty, Qty, Quantity", "Number", "Yes", "Returned units (≥ 0)"],
                ["amount", "ReturnAmt, BillAmount, Amount", "Float", "Yes", "Refund/credit value (INR)"],
                ["reason", "Return Reason, Reason", "String", "No", "Optional customer return reason"],
            ],
        ),
        (
            "3.6 Stock on Hand — stock.xlsx (Optional Override)",
            "Upload via Upload &amp; Pipeline tab when physical stock counts are available. "
            "If omitted, SNUSHA estimates stock as: Inward Merchandise − Sales + Customer Returns.",
            [
                ["store", "Store, Branch, Company", "String", "Yes", "Store holding the stock"],
                ["product", "Product, Final Product, finalproduct, SKU", "String", "Yes", "Product line identifier"],
                ["qty", "Quantity on hand, Qty, Quantity, Stock", "Number", "Yes", "Current physical units on hand"],
                ["unit_cost", "Unit Cost, Cost, Purchase Rate, Pur.Rate", "Float", "No", "Overrides unit cost for valuation"],
            ],
        ),
        (
            "3.7 Product Master — product.xlsx (Optional Override)",
            "Upload to supply high-resolution product picture URLs and curated catalogue metadata.",
            [
                ["product", "Product, Final Product, finalproduct, SKU", "String", "Yes", "Product line key (matches Sales/Inward)"],
                ["category", "Category, Departments, Department", "String", "No", "Category grouping"],
                ["sub_category", "Sub-category, SubCategory, Section", "String", "No", "Sub-category grouping"],
                ["color", "Colour, Color", "String", "No", "Primary colour"],
                ["theme", "Theme, Design", "String", "No", "Design / collection theme"],
                ["unit_cost", "Unit Cost, Cost, Purchase Rate", "Float", "No", "Standard unit cost"],
                ["picture_link", "Picture link, Picture, Image, Image URL, picture_link", "URL", "Recommended", "Displayed in Product Catalogue cards"],
                ["supplier", "Supplier, Vendor", "String", "No", "Default supplier"],
            ],
        ),
        (
            "3.8 Supplier Master — supplier.xlsx (Optional Override)",
            "Upload to set accurate supplier cities, credit days (for payment due dates), and lead times. "
            "These can also be edited directly inside the Suppliers tab in the app.",
            [
                ["supplier", "Supplier, Name, Vendor", "String", "Yes", "Supplier key (matches Inward/Sales)"],
                ["city", "City, Location", "String", "No", "Supplier city"],
                ["credit_days", "Credit days, CreditDays, credit_days", "Integer", "No", "Default: 30 days (used for due date = inward + credit)"],
                ["lead_time_days", "Lead time, LeadTime, lead_time_days", "Integer", "No", "Default: 14 days (used in order qty formula)"],
            ],
        ),
    ]

    for title, desc, rows in datasets:
        story.append(Paragraph(title, s_h3))
        story.append(Paragraph(desc, s_body))
        story.append(make_table(
            ["Canonical Field", "Accepted Raw Column Aliases", "Type", "Req?", "Notes / Usage"],
            rows,
            [27 * mm, 52 * mm, 14 * mm, 23 * mm, 62 * mm],
        ))
        story.append(Spacer(1, 2))

    # Page / Section 4: Business Rules & Quality Checklist
    story.append(PageBreak())
    story.append(Paragraph("4. Key Business Rules Applied to These Datasets", s_h2))
    rules_rows = [
        ["Gross Margin %", "(selling_price − unit_cost) ÷ selling_price × 100"],
        ["Stock Valuation", "stock_on_hand × unit_cost"],
        ["Order Quantity", "forecast_demand(lead_time + review_period) + safety_stock − stock_on_hand − stock_on_order"],
        ["Stock Transfer Trigger", "Store A has surplus, Store B is short, and expected unit margin &gt; transfer cost (default Rs 150/unit)"],
        ["Supplier Scorecard", "On-Time Delivery 30% + Quality (inverse return rate) 30% + Sell-Through 25% + Margin 15%"],
        ["Supplier Recommendation", "Score ≥ 70: Continue · Score 50–69.9: Review · Score &lt; 50: Stop"],
        ["Estimated Payment Due Date", "inward_date + credit_days (Paid/Unpaid status is manual; performance never delays due payments)"],
        ["Shopper Mode Privacy", "Hides unit_cost, gross_margin_pct, supplier, and supplier_city from Product Catalogue &amp; AI Assistant"],
    ]
    story.append(make_table(
        ["Rule / Metric", "Formula / Behavior"],
        rules_rows,
        [52 * mm, 126 * mm],
    ))

    story.append(Spacer(1, 10))
    story.append(Paragraph("5. Inventory Liquidation &amp; Margin Reduction Schedule", s_h2))
    liq_rows = [
        ["0 to 3 months (Standard)", "80%", "Standard baseline margin on every product.", "No"],
        ["Above 3 months", "55%", "Reduce margin from 80% to 55% to improve sell-through.", "No"],
        ["Above 6 months", "30%", "Reduce margin to 30% for active clearance.", "No"],
        ["Above 9 months", "20%", "Reduce margin to 20% for deep liquidation.", "No"],
        ["Above 12 months", "≤ 0%", "Cost-to-cost or loss sale to clear aged stock.", "Yes (Required)"],
    ]
    story.append(make_table(
        ["Stock Age Tier (from Inward Date)", "Target Margin %", "Pricing / Liquidation Action", "Approval?"],
        liq_rows,
        [52 * mm, 28 * mm, 74 * mm, 24 * mm],
    ))

    story.append(Spacer(1, 10))
    story.append(Paragraph("6. Data Preparation &amp; Quality Checklist", s_h2))
    checklist = [
        "• Save all files as Excel <b>.xlsx</b> format with headers in <b>Row 1</b> (avoid merged title banners above headers).",
        "• Remove completely blank rows or summary 'Grand Total' rows at the bottom of sheets before uploading.",
        "• Use consistent date formats across all sheets (recommended: <b>YYYY-MM-DD</b> or Excel native date cells).",
        "• Ensure store/branch names clearly identify each store (e.g., <i>SNUSHA</i> vs <i>SNUSHA DESIGNER</i>).",
        "• Keep quantities and rates numeric (no currency symbols like 'Rs' or '$' typed as text inside numeric columns).",
        "• After uploading any file in the <b>Upload &amp; Pipeline</b> tab, review the auto-detected D1 schema mapping and click <b>Run Pipeline Now</b> to refresh D2–D4 Parquet stores and forecasts.",
        "• For the <b>Product Catalogue</b>, include direct image URLs (<i>https://...</i>) in the <i>picture_link</i> column of <i>product.xlsx</i> or edit individual product cards in the UI.",
    ]
    for line in checklist:
        story.append(Paragraph(line, s_body))

    doc.build(story, onFirstPage=header_footer, onLaterPages=header_footer)
    print(f"PDF generated: {OUT_PATH} ({OUT_PATH.stat().st_size:,} bytes)")


if __name__ == "__main__":
    build_pdf()
