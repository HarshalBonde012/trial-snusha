from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    email: str
    password: str


class RegisterRequest(BaseModel):
    email: str
    name: str
    password: str
    role: str = "manager"


class SchemaMappingApproveRequest(BaseModel):
    dataset_name: str
    mapping: Dict[str, Optional[str]]
    approved_by: str = "admin"


class SupplierUpdateRequest(BaseModel):
    city: Optional[str] = None
    credit_days: Optional[int] = Field(default=None, ge=0, le=365)
    lead_time_days: Optional[int] = Field(default=None, ge=1, le=180)
    on_time_delivery_pct: Optional[float] = Field(default=None, ge=0, le=100)
    notes: Optional[str] = None


class PaymentStatusUpdateRequest(BaseModel):
    inward_no: str
    supplier_name: str
    status: str  # Paid | Unpaid | Unknown
    paid_date: Optional[str] = None
    notes: Optional[str] = ""


class ProductUpdateRequest(BaseModel):
    picture_link: Optional[str] = None
    category: Optional[str] = None
    sub_category: Optional[str] = None
    color: Optional[str] = None
    theme: Optional[str] = None


class LiquidationApprovalRequest(BaseModel):
    store: str
    product: str
    proposed_margin_pct: float
    proposed_price: float
    status: str = "Approved"
    approved_by: str = "SNUSHA Admin"
    notes: Optional[str] = ""


class ReportTemplateCreateRequest(BaseModel):
    name: str
    dataset: str
    columns: List[str]
    filters: Dict[str, Any] = Field(default_factory=dict)


class CustomReportRequest(BaseModel):
    dataset: str
    columns: List[str]
    filters: Dict[str, Any] = Field(default_factory=dict)
    limit: int = 200


class ChatRequest(BaseModel):
    question: str
    mode: str = "staff"  # staff | shopper
    user_email: Optional[str] = "anonymous"


class MappingProfileValidateRequest(BaseModel):
    source_system: str  # TALLY | ERP
    dataset_type: str = "sales"
    mapping: Dict[str, Optional[str]]
    approve: bool = True
    approved_by: str = "SNUSHA Admin"


class IdentityResolveRequest(BaseModel):
    mapping_status: str  # matched | cold_start | blocked
    canonical_category: Optional[str] = None
    notes: Optional[str] = ""


class ModelApproveRequest(BaseModel):
    approved_by: str = "SNUSHA Admin"


class TwoLayerForecastRequest(BaseModel):
    horizons: List[str] = Field(default_factory=lambda: ["10d", "30d", "90d", "365d"])
    group_by: str = "category"
    branch: Optional[str] = None

