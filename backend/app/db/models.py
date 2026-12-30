from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, DateTime, Float, Integer, String, Text

from app.db.database import Base


def utcnow():
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    name = Column(String(255), nullable=False)
    role = Column(String(50), default="manager", nullable=False)  # admin | manager | shopper
    password_hash = Column(String(512), nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)


class PipelineRun(Base):
    __tablename__ = "pipeline_runs"

    id = Column(Integer, primary_key=True, index=True)
    stage = Column(String(50), nullable=False)  # D0 | D1 | D2 | D3 | D4 | FULL
    status = Column(String(50), nullable=False)  # running | completed | failed
    summary_json = Column(Text, default="{}")
    error_message = Column(Text, nullable=True)
    started_at = Column(DateTime(timezone=True), default=utcnow)
    finished_at = Column(DateTime(timezone=True), nullable=True)


class SchemaMapping(Base):
    __tablename__ = "schema_mappings"

    id = Column(Integer, primary_key=True, index=True)
    dataset_name = Column(String(100), unique=True, index=True, nullable=False)
    source_file = Column(String(500), nullable=True)
    mapping_json = Column(Text, nullable=False)  # {canonical_field: source_column}
    unmapped_json = Column(Text, default="[]")
    approved = Column(Boolean, default=True)
    approved_by = Column(String(255), nullable=True)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class SupplierProfile(Base):
    __tablename__ = "supplier_profiles"

    id = Column(Integer, primary_key=True, index=True)
    supplier_key = Column(String(255), unique=True, index=True, nullable=False)
    supplier_name = Column(String(255), nullable=False)
    city = Column(String(255), default="Unknown")
    credit_days = Column(Integer, default=30)
    lead_time_days = Column(Integer, default=14)
    on_time_delivery_pct = Column(Float, default=85.0)
    notes = Column(Text, default="")
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ProductOverride(Base):
    __tablename__ = "product_overrides"

    id = Column(Integer, primary_key=True, index=True)
    product_key = Column(String(255), unique=True, index=True, nullable=False)
    product_name = Column(String(255), nullable=False)
    picture_link = Column(Text, default="")
    category = Column(String(255), nullable=True)
    sub_category = Column(String(255), nullable=True)
    color = Column(String(100), nullable=True)
    theme = Column(String(255), nullable=True)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class PaymentStatus(Base):
    __tablename__ = "payment_statuses"

    id = Column(Integer, primary_key=True, index=True)
    inward_no = Column(String(255), unique=True, index=True, nullable=False)
    supplier_name = Column(String(255), nullable=False)
    status = Column(String(50), default="Unknown")  # Paid | Unpaid | Unknown
    paid_date = Column(String(50), nullable=True)
    notes = Column(Text, default="")
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class LiquidationApproval(Base):
    __tablename__ = "liquidation_approvals"

    id = Column(Integer, primary_key=True, index=True)
    approval_key = Column(String(500), unique=True, index=True, nullable=False)
    store = Column(String(255), nullable=False)
    product = Column(String(255), nullable=False)
    proposed_margin_pct = Column(Float, nullable=False)
    proposed_price = Column(Float, nullable=False)
    status = Column(String(50), default="Approved")  # Approved | Rejected | Pending
    approved_by = Column(String(255), nullable=False)
    notes = Column(Text, default="")
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class SavedReportTemplate(Base):
    __tablename__ = "saved_report_templates"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    dataset = Column(String(100), nullable=False)  # sales | stock | suppliers | forecast | transfers | orders | liquidation | payments | products
    columns_json = Column(Text, nullable=False)
    filters_json = Column(Text, default="{}")
    created_by = Column(String(255), default="system")
    created_at = Column(DateTime(timezone=True), default=utcnow)


class ChatLog(Base):
    __tablename__ = "chat_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_email = Column(String(255), default="anonymous")
    mode = Column(String(50), default="staff")  # staff | shopper
    question = Column(Text, nullable=False)
    answer = Column(Text, nullable=False)
    answered = Column(Boolean, default=True)
    sources_json = Column(Text, default="[]")
    created_at = Column(DateTime(timezone=True), default=utcnow)


# ============================================================
# Two-Layer ML Forecasting Architecture Tables
# ============================================================

class DataUpload(Base):
    __tablename__ = "data_uploads"

    id = Column(Integer, primary_key=True, index=True)
    upload_id = Column(String(100), unique=True, index=True, nullable=False)
    source_system = Column(String(20), nullable=False)  # TALLY | ERP
    dataset_type = Column(String(50), default="sales")  # sales | returns | product | stock
    branch_scope = Column(String(100), default="ALL")
    original_filename = Column(String(500), nullable=False)
    stored_path = Column(String(1000), nullable=False)
    sha256_checksum = Column(String(64), nullable=False)
    row_count = Column(Integer, default=0)
    date_min = Column(String(30), nullable=True)
    date_max = Column(String(30), nullable=True)
    owner = Column(String(255), default="admin")
    status = Column(String(40), default="validated")  # uploaded | validated | warning | failed
    validation_issues_json = Column(Text, default="[]")
    created_at = Column(DateTime(timezone=True), default=utcnow)


class MappingProfile(Base):
    __tablename__ = "mapping_profiles"

    id = Column(Integer, primary_key=True, index=True)
    source_system = Column(String(20), nullable=False)  # TALLY | ERP
    dataset_type = Column(String(50), default="sales")
    version = Column(Integer, default=1)
    mapping_json = Column(Text, nullable=False)
    unmapped_json = Column(Text, default="[]")
    approved = Column(Boolean, default=False)
    approved_by = Column(String(255), nullable=True)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ProductIdentityMapping(Base):
    __tablename__ = "product_identity_mappings"

    id = Column(Integer, primary_key=True, index=True)
    canonical_product_id = Column(String(100), index=True, nullable=False)
    source_system = Column(String(20), nullable=False)  # TALLY | ERP
    sku_source = Column(String(255), default="")
    barcode_source = Column(String(255), default="")
    item_desc = Column(String(500), default="")
    category_source = Column(String(255), default="")
    canonical_category = Column(String(255), default="")
    sub_category = Column(String(255), default="")
    color = Column(String(100), default="Assorted")
    size = Column(String(100), default="Free")
    design = Column(String(255), default="Classic")
    mapping_status = Column(String(40), default="matched")  # matched | cold_start | needs_review | blocked
    confidence = Column(String(20), default="High")  # High | Medium | Low
    notes = Column(Text, default="")
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class TwoLayerPipelineJob(Base):
    __tablename__ = "two_layer_pipeline_jobs"

    id = Column(Integer, primary_key=True, index=True)
    pipeline_run_id = Column(String(100), unique=True, index=True, nullable=False)
    status = Column(String(40), default="queued")  # queued | running | completed | failed
    stage = Column(String(100), default="Initializing")
    progress_pct = Column(Integer, default=0)
    logs_json = Column(Text, default="[]")
    summary_json = Column(Text, default="{}")
    error_message = Column(Text, nullable=True)
    started_at = Column(DateTime(timezone=True), default=utcnow)
    finished_at = Column(DateTime(timezone=True), nullable=True)


class ModelCandidate(Base):
    __tablename__ = "model_candidates"

    id = Column(Integer, primary_key=True, index=True)
    pipeline_run_id = Column(String(100), index=True, nullable=False)
    candidate_key = Column(String(100), nullable=False)
    algorithm_name = Column(String(150), nullable=False)
    source_layer = Column(String(20), nullable=False)  # TALLY | ERP
    horizon = Column(String(20), nullable=False)  # 10d | 30d | 90d | 365d
    grain = Column(String(40), default="category")  # category | product
    wape_pct = Column(Float, nullable=True)
    mae = Column(Float, nullable=True)
    rmse = Column(Float, nullable=True)
    bias_pct = Column(Float, nullable=True)
    smape_pct = Column(Float, nullable=True)
    accuracy_pct = Column(Float, nullable=True)
    sample_size = Column(Integer, default=0)
    validation_window = Column(String(120), default="")
    is_insufficient_data = Column(Boolean, default=False)
    status = Column(String(40), default="candidate")  # candidate | approved | production | retired
    artifact_path = Column(String(500), nullable=True)
    notes = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=utcnow)


class ActiveModelPointer(Base):
    __tablename__ = "active_model_pointer"

    id = Column(Integer, primary_key=True, index=True)
    pointer_key = Column(String(50), unique=True, default="default")
    model_candidate_id = Column(Integer, nullable=True)
    algorithm_name = Column(String(150), nullable=False)
    version_tag = Column(String(100), nullable=False)
    pipeline_run_id = Column(String(100), nullable=False)
    approved_by = Column(String(255), default="SNUSHA Admin")
    previous_model_candidate_id = Column(Integer, nullable=True)
    previous_algorithm_name = Column(String(150), nullable=True)
    previous_version_tag = Column(String(100), nullable=True)
    approved_at = Column(DateTime(timezone=True), default=utcnow)

