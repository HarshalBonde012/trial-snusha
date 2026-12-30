from pathlib import Path
from typing import List, Tuple
from pydantic_settings import BaseSettings, SettingsConfigDict


# Project root: c:\JSC\snusha (works whether run from root or backend/)
BASE_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    APP_NAME: str = "SNUSHA Retail Intelligence"
    APP_VERSION: str = "1.0.0"
    APP_ENV: str = "development"
    DEBUG: bool = True
    API_PREFIX: str = "/api/v1"

    # Paths (resolved relative to project root if relative)
    DATA_DIR: str = "data"
    RAW_DATA_DIR: str = "data/raw"
    PROCESSED_DATA_DIR: str = "data/processed"
    UPLOAD_DIR: str = "data/uploads"
    MODELS_DIR: str = "models"
    REPORTS_DIR: str = "reports"

    # Database (SQLite default for zero-config local dev; PostgreSQL in production)
    DATABASE_URL: str = f"sqlite:///{(BASE_DIR / 'data' / 'snusha.db').as_posix()}"

    # Security
    SECRET_KEY: str = "snusha-dev-secret-change-in-production"
    TOKEN_TTL_HOURS: int = 24

    # Optional external LLM (app runs offline with grounded analytical engine when empty)
    OPENAI_API_KEY: str = ""
    LLM_MODEL: str = "gpt-4o-mini"

    # Business rules from SNUSHA Application Architecture Report
    DEFAULT_CREDIT_DAYS: int = 30
    DEFAULT_LEAD_TIME_DAYS: int = 14
    DEFAULT_REVIEW_PERIOD_DAYS: int = 14
    SAFETY_STOCK_DAYS: int = 7
    DEFAULT_TRANSFER_COST_PER_UNIT: float = 150.0

    # Supplier scorecard weights (sum = 1.00)
    SUPPLIER_WEIGHT_ON_TIME: float = 0.30
    SUPPLIER_WEIGHT_QUALITY: float = 0.30
    SUPPLIER_WEIGHT_SELL_THROUGH: float = 0.25
    SUPPLIER_WEIGHT_MARGIN: float = 0.15

    # Baseline margin for liquidation rules
    BASELINE_MARGIN_PCT: float = 80.0

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    def resolve_path(self, rel_or_abs: str) -> Path:
        p = Path(rel_or_abs)
        return p if p.is_absolute() else (BASE_DIR / p)

    @property
    def data_path(self) -> Path:
        return self.resolve_path(self.DATA_DIR)

    @property
    def raw_data_path(self) -> Path:
        return self.resolve_path(self.RAW_DATA_DIR)

    @property
    def processed_data_path(self) -> Path:
        return self.resolve_path(self.PROCESSED_DATA_DIR)

    @property
    def upload_path(self) -> Path:
        return self.resolve_path(self.UPLOAD_DIR)

    @property
    def models_path(self) -> Path:
        return self.resolve_path(self.MODELS_DIR)

    @property
    def reports_path(self) -> Path:
        return self.resolve_path(self.REPORTS_DIR)

    @property
    def resolved_database_url(self) -> str:
        url = self.DATABASE_URL
        if url.startswith("sqlite:///") and not url.startswith("sqlite:////"):
            rel = url[len("sqlite:///"):]
            p = Path(rel)
            if not p.is_absolute():
                return f"sqlite:///{(BASE_DIR / p).as_posix()}"
        return url


# Liquidation & Margin Reduction Schedule (PDF Page 4)
# (min_months_exclusive, max_months_inclusive, bucket_label, target_margin_pct, action_label, requires_approval)
LIQUIDATION_TIERS: List[Tuple[float, float, str, float, str, bool]] = [
    (-1.0, 3.0, "0–3 months (Standard)", 80.0, "Standard base margin on every product.", False),
    (3.0, 6.0, "Above 3 months", 55.0, "Reduce margin from 80% to 55% to improve sell-through.", False),
    (6.0, 9.0, "Above 6 months", 30.0, "Reduce margin to 30% for active clearance.", False),
    (9.0, 12.0, "Above 9 months", 20.0, "Reduce margin to 20% for deep liquidation.", False),
    (12.0, 1e9, "Above 12 months", 0.0, "Cost-to-cost or loss sale to clear aged stock. Requires approval.", True),
]

FORECAST_HORIZONS = {
    "10d": {"days": 10, "step": "daily", "label": "10 Days (Daily)", "use": "Transfers and urgent refills"},
    "30d": {"days": 30, "step": "weekly", "label": "30 Days (Daily/Weekly)", "use": "Supplier orders"},
    "90d": {"days": 90, "step": "weekly", "label": "90 Days (Quarterly)", "use": "Purchase and payment planning"},
    "1y": {"days": 365, "step": "monthly", "label": "1 Year (Monthly)", "use": "Budget and range planning"},
}


settings = Settings()
