import re
from typing import Tuple
import pandas as pd

from app.core.config import LIQUIDATION_TIERS


CHARGE_KEYWORDS = (
    "freight",
    "shoping charge",
    "shopping charge",
    "shipping charge",
    "transport",
    "packing charge",
    "courier",
    "misc charge",
    "service charge",
    "delivery charge",
)


def normalize_text(value) -> str:
    if pd.isna(value):
        return ""
    return re.sub(r"\s+", " ", str(value).strip())


def normalize_store(value) -> str:
    text = normalize_text(value).casefold()
    if not text:
        return "UNKNOWN"
    if "designer" in text:
        return "SNUSHA DESIGNER"
    if "snusha" in text or "silk" in text:
        return "SNUSHA"
    return text.upper()


def normalize_product(value) -> str:
    text = normalize_text(value)
    if not text:
        return "UNSPECIFIED PRODUCT"
    return text.upper()


def normalize_supplier(value) -> str:
    text = normalize_text(value)
    if not text:
        return "UNKNOWN SUPPLIER"
    return text.upper()


def is_charge_item(product_name: str, category: str = "") -> bool:
    combined = f"{product_name} {category}".casefold()
    return any(kw in combined for kw in CHARGE_KEYWORDS)


def calc_gross_margin_pct(selling_price: float, unit_cost: float) -> float:
    """Gross margin % = (selling price - unit cost) / selling price * 100"""
    if selling_price is None or pd.isna(selling_price) or selling_price <= 0:
        return 0.0
    cost = 0.0 if (unit_cost is None or pd.isna(unit_cost)) else float(unit_cost)
    return round((float(selling_price) - cost) / float(selling_price) * 100.0, 2)


def get_liquidation_tier(stock_age_months: float) -> Tuple[str, float, str, bool]:
    """Return (age_bucket, target_margin_pct, pricing_action, requires_approval)."""
    age = max(0.0, float(stock_age_months or 0.0))
    for low_excl, high_incl, bucket, target_margin, action, req_approval in LIQUIDATION_TIERS:
        if low_excl < age <= high_incl:
            return bucket, target_margin, action, req_approval
    return LIQUIDATION_TIERS[-1][2], LIQUIDATION_TIERS[-1][3], LIQUIDATION_TIERS[-1][4], LIQUIDATION_TIERS[-1][5]


def suggested_liquidation_price(unit_cost: float, target_margin_pct: float) -> float:
    """Price to hit target gross margin %: price = cost / (1 - margin/100)."""
    cost = max(0.0, float(unit_cost or 0.0))
    if target_margin_pct <= 0:
        return round(cost, 2)
    margin_ratio = min(0.95, target_margin_pct / 100.0)
    return round(cost / (1.0 - margin_ratio), 2)


def safe_read_excel(path) -> pd.DataFrame:
    df = pd.read_excel(path, engine="openpyxl")
    # Clean duplicate or unnamed index artifacts
    drop_cols = [c for c in df.columns if str(c).startswith("Unnamed:")]
    if drop_cols:
        df = df.drop(columns=drop_cols)
    df.columns = [str(c).strip() for c in df.columns]
    return df
