import json
from typing import Any, Dict, List

import pandas as pd
from sqlalchemy.orm import Session

from app.db.models import ChatLog
from app.services.data_store import store


def _fmt_inr(val: float) -> str:
    return f"₹{val:,.0f}"


def generate_executive_summary(db: Session) -> Dict[str, Any]:
    """Plain-language summary strictly computed from verified backend metrics."""
    sales = store.sales()
    stock = store.stock()
    sup = store.suppliers(db)
    transfers = store.transfers()
    orders = store.supplier_orders()
    liq = store.liquidation(db)
    manifests = store.manifests()

    total_rev = float(sales[~sales["is_charge"]]["revenue"].sum()) if not sales.empty else 0.0
    total_units_sold = float(sales[~sales["is_charge"]]["qty"].sum()) if not sales.empty else 0.0
    avg_margin = float(sales[~sales["is_charge"]]["gross_margin_pct"].mean()) if not sales.empty else 0.0
    stock_units = float(stock["stock_on_hand"].sum()) if not stock.empty else 0.0
    stock_val = float(stock["stock_value"].sum()) if not stock.empty else 0.0

    cont_count = int((sup["recommendation"] == "Continue").sum()) if not sup.empty else 0
    stop_count = int((sup["recommendation"] == "Stop").sum()) if not sup.empty else 0
    aged_12 = int((liq["stock_age_months"] > 12).sum()) if not liq.empty else 0
    f30_units = manifests.get("d4", {}).get("horizon_totals", {}).get("30d", {}).get("units", 0)
    f30_rev = manifests.get("d4", {}).get("horizon_totals", {}).get("30d", {}).get("revenue", 0)

    summary_text = (
        f"Across SNUSHA and SNUSHA DESIGNER, historical merchandise sales total {_fmt_inr(total_rev)} "
        f"({total_units_sold:,.0f} units) at an average gross margin of {avg_margin:.1f}%. "
        f"Estimated stock on hand is {stock_units:,.0f} units valued at {_fmt_inr(stock_val)}. "
        f"The LightGBM model projects {f30_units:,.0f} units ({_fmt_inr(f30_rev)}) over the next 30 days. "
        f"Action center flags {len(transfers)} profitable store transfer(s), {len(orders)} supplier reorder(s), "
        f"and {aged_12} aged stock line(s) (>12 months) requiring approval for cost-to-cost liquidation. "
        f"Of {len(sup)} scored suppliers, {cont_count} are rated Continue and {stop_count} are flagged Stop."
    )

    return {
        "summary_text": summary_text,
        "kpis": {
            "Total Revenue": _fmt_inr(total_rev),
            "Total Units Sold": f"{total_units_sold:,.0f}",
            "Average Gross Margin": f"{avg_margin:.1f}%",
            "Stock Units Held": f"{stock_units:,.0f}",
            "Stock Value": _fmt_inr(stock_val),
            "30-Day Forecast Units": f"{f30_units:,.0f}",
            "30-Day Forecast Revenue": _fmt_inr(f30_rev),
            "Recommended Transfers": str(len(transfers)),
            "Recommended Supplier Orders": str(len(orders)),
            "Suppliers to Continue": str(cont_count),
            "Suppliers to Stop": str(stop_count),
            "Aged Stock >12m (Approval Req.)": str(aged_12),
        },
    }


def answer_question(question: str, mode: str, user_email: str, db: Session) -> Dict[str, Any]:
    """
    Strictly grounded read-only AI assistant.
    - All numbers come from the backend data store, never hallucinated.
    - Cannot modify data or approve actions.
    - In 'shopper' mode, hides cost, margin, and supplier details.
    """
    q = (question or "").strip()
    ql = q.casefold()
    is_shopper = mode.lower() == "shopper"
    sources: List[str] = []
    answered = True

    # Guardrail: shopper cannot access cost, margin, or supplier data
    if is_shopper and any(w in ql for w in ("supplier", "cost", "margin", "profit", "liquidation", "payment", "credit", "purchase rate")):
        answer = (
            "In Shopper Mode, cost, margin, payment, and supplier information is restricted. "
            "You can ask about available products, categories, colours, themes, or how to use the app."
        )
        sources = ["Access Policy (Shopper Mode)"]
    # Guardrail: read-only assistant
    elif any(w in ql for w in ("delete ", "approve ", "update ", "change price", "mark paid", "modify ")):
        answer = (
            "I am a read-only analytical assistant and cannot modify data or approve actions. "
            "Please use the Actions Center, Suppliers, or Inward & Payments tabs directly to apply changes or approvals."
        )
        sources = ["Read-Only Assistant Policy"]
    # Question: Help / report builder
    elif "add a column" in ql or "report" in ql or "export" in ql:
        answer = (
            "To add a column to your report: open the Report Builder tab, select a dataset "
            "(Sales, Stock, Suppliers, Payments, Liquidation, Transfers, Orders, or Forecast), "
            "check the columns you want included, preview the table, optionally save it as a template, "
            "and click Download Excel or Download PDF."
        )
        sources = ["Report Builder Guide"]
    # Question: Last month's sales / store sales
    elif any(w in ql for w in ("sales", "revenue", "sold", "last month")):
        sales = store.sales()
        if sales.empty:
            answer = "No sales data is loaded yet. Run the pipeline from the Upload & Pipeline tab."
            answered = False
        else:
            sm = sales[~sales["is_charge"]]
            max_d = sm["date"].max()
            last_30 = sm[sm["date"] >= max_d - pd.Timedelta(days=29)]
            target_store = None
            if "designer" in ql:
                target_store = "SNUSHA DESIGNER"
            elif "snusha" in ql or "store a" in ql or "silk" in ql:
                target_store = "SNUSHA"
            if target_store:
                sub = last_30[last_30["store"] == target_store]
                all_sub = sm[sm["store"] == target_store]
                answer = (
                    f"For {target_store} in the latest 30 days (ending {max_d.date()}): "
                    f"revenue was {_fmt_inr(sub['revenue'].sum())} across {sub['qty'].sum():,.0f} units. "
                    f"All-time revenue for {target_store} is {_fmt_inr(all_sub['revenue'].sum())} ({all_sub['qty'].sum():,.0f} units)."
                )
            else:
                by_store = last_30.groupby("store")["revenue"].sum().to_dict()
                parts = [f"{s}: {_fmt_inr(r)}" for s, r in by_store.items()]
                answer = (
                    f"Latest 30-day merchandise sales (ending {max_d.date()}) totalled "
                    f"{_fmt_inr(last_30['revenue'].sum())} ({last_30['qty'].sum():,.0f} units). "
                    f"Breakdown — " + " | ".join(parts) + "."
                )
            sources = ["D2 Cleaned Sales Parquet"]
    # Question: Stockouts / run out in 10 days
    elif any(w in ql for w in ("run out", "stockout", "10 day", "urgent", "low stock", "refill")):
        f = store.forecast_daily()
        st = store.stock()
        if f.empty or st.empty:
            answer = "Forecast or stock data is not available yet."
            answered = False
        else:
            min_d = f["date"].min()
            f10 = f[f["date"] <= min_d + pd.Timedelta(days=9)].groupby(["store", "product"], as_index=False)["forecast_qty"].sum()
            merged = st[["store", "product", "stock_on_hand"]].merge(f10, on=["store", "product"], how="inner")
            risk = merged[merged["stock_on_hand"] < merged["forecast_qty"]].sort_values("forecast_qty", ascending=False)
            if risk.empty:
                answer = "No products are projected to run out within the next 10 days based on current stock and forecasts."
            else:
                top_lines = [
                    f"{r['product']} ({r['store']}: {int(r['stock_on_hand'])} on hand vs {r['forecast_qty']:.1f} forecast)"
                    for _, r in risk.head(6).iterrows()
                ]
                answer = (
                    f"{len(risk)} store-product item(s) may run out in the next 10 days. Top risks: "
                    + "; ".join(top_lines) + "."
                )
            sources = ["D3 Stock Valuation", "D4 10-Day LightGBM Forecast"]
    # Question: Transfers
    elif "transfer" in ql:
        tr = store.transfers()
        if tr.empty:
            answer = "There are currently no profitable inter-store stock transfer recommendations."
        else:
            top = tr.head(5)
            lines = [
                f"{r['product']} ({int(r['recommended_qty'])} units: {r['from_store']} → {r['to_store']}, est. gain {_fmt_inr(r['expected_net_gain'])})"
                for _, r in top.iterrows()
            ]
            answer = f"{len(tr)} profitable transfer(s) are recommended. Top moves: " + "; ".join(lines) + "."
        sources = ["D4 Transfer Engine"]
    # Question: Liquidation / aged stock / margin rules
    elif any(w in ql for w in ("liquidat", "aged", "clearance", "old stock")):
        liq = store.liquidation(db)
        if liq.empty:
            answer = "No liquidation records are available yet."
            answered = False
        else:
            b12 = liq[liq["stock_age_months"] > 12]
            b6 = liq[(liq["stock_age_months"] > 6) & (liq["stock_age_months"] <= 12)]
            b3 = liq[(liq["stock_age_months"] > 3) & (liq["stock_age_months"] <= 6)]
            answer = (
                f"Liquidation schedule (80% base → 55% >3m → 30% >6m → 20% >9m → ≤0% >12m): "
                f"{len(b3)} item(s) in 3–6m tier (55%), {len(b6)} item(s) in 6–12m clearance (20–30%), "
                f"and {len(b12)} aged item(s) above 12 months requiring approval for cost-to-cost/loss sale "
                f"(stock value {_fmt_inr(b12['stock_value'].sum())})."
            )
            sources = ["D3 Liquidation Schedule"]
    # Question: Supplier scorecard / stop / continue
    elif any(w in ql for w in ("supplier", "vendor", "scorecard", "stop", "continue")):
        sup = store.suppliers(db)
        if sup.empty:
            answer = "No supplier scorecard data is available yet."
            answered = False
        else:
            cont = sup[sup["recommendation"] == "Continue"]
            rev = sup[sup["recommendation"] == "Review"]
            stop = sup[sup["recommendation"] == "Stop"]
            top_names = ", ".join(cont.head(5)["supplier"].tolist()) or "None"
            stop_names = ", ".join(stop.head(5)["supplier"].tolist()) or "None"
            answer = (
                f"Out of {len(sup)} scored suppliers (30% on-time · 30% quality · 25% sell-through · 15% margin): "
                f"{len(cont)} Continue, {len(rev)} Review, {len(stop)} Stop. "
                f"Top Continue: {top_names}. Top flagged Stop: {stop_names}."
            )
            sources = ["D3 Supplier Scorecard"]
    # Question: Payments / due dates
    elif any(w in ql for w in ("payment", "due", "overdue", "credit")):
        pay = store.payments(db)
        if pay.empty:
            answer = "No supplier payment schedule data is available."
            answered = False
        else:
            overdue = pay[pay["due_bucket"] == "Overdue (Est.)"]
            due30 = pay[pay["due_bucket"] == "Due ≤ 30 days"]
            answer = (
                f"Estimated payment schedule ({len(pay)} inward bills, computed as inward date + credit days): "
                f"{len(overdue)} bill(s) estimated overdue ({_fmt_inr(overdue['amount_due'].sum())}), "
                f"{len(due30)} bill(s) due within 30 days ({_fmt_inr(due30['amount_due'].sum())}). "
                f"Paid/unpaid status is manual until marked in the Inward & Payments tab."
            )
            sources = ["D3 Payment Schedules"]
    # Question: Product catalog / categories
    elif any(w in ql for w in ("product", "category", "colour", "color", "theme", "catalog")):
        pm = store.products(db)
        if pm.empty:
            answer = "Product catalogue is not loaded yet."
            answered = False
        else:
            cats = pm["category"].value_counts().head(6).to_dict()
            cat_str = ", ".join(f"{k} ({v})" for k, v in cats.items())
            answer = f"We currently carry {len(pm)} product lines across categories: {cat_str}."
            sources = ["D2 Product Master"]
    else:
        answer = (
            "I could not match that question to a verified backend metric yet. Try asking: "
            "\"What were last month's sales for SNUSHA?\", \"Which products may run out in the next 10 days?\", "
            "\"Which suppliers should we stop?\", \"Show aged stock for liquidation\", or \"How do I add a column to my report?\""
        )
        answered = False
        sources = []

    log = ChatLog(
        user_email=user_email or "anonymous",
        mode="shopper" if is_shopper else "staff",
        question=q,
        answer=answer,
        answered=answered,
        sources_json=json.dumps(sources),
    )
    db.add(log)
    db.commit()
    db.refresh(log)

    return {
        "id": log.id,
        "question": q,
        "answer": answer,
        "mode": log.mode,
        "answered": answered,
        "sources": sources,
    }
