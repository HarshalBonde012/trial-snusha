import json
import shutil
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.database import get_db
from app.db.models import PipelineRun, SchemaMapping
from app.pipelines.d0_d1_ingest import infer_schema_mapping
from app.pipelines.common import safe_read_excel
from app.pipelines.runner import run_full_pipeline
from app.schemas.models import SchemaMappingApproveRequest
from app.services.data_store import store

router = APIRouter(prefix="/pipeline", tags=["Pipeline & Upload"])

ALLOWED_UPLOAD_TYPES = {
    "sales",
    "inward",
    "stock",
    "product",
    "supplier",
    "supplier_returns",
    "customer_returns_designer",
    "customer_returns_silk",
}


@router.get("/status")
def pipeline_status(db: Session = Depends(get_db)):
    runs = db.query(PipelineRun).order_by(PipelineRun.id.desc()).limit(10).all()
    manifests = store.manifests()
    return {
        "manifests": manifests,
        "runs": [
            {
                "id": r.id,
                "stage": r.stage,
                "status": r.status,
                "error_message": r.error_message,
                "started_at": r.started_at.isoformat() if r.started_at else None,
                "finished_at": r.finished_at.isoformat() if r.finished_at else None,
            }
            for r in runs
        ],
    }


@router.post("/run")
def trigger_pipeline():
    try:
        result = run_full_pipeline()
        return result
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Pipeline failed: {exc}")


@router.post("/upload/{dataset_type}")
def upload_dataset(dataset_type: str, file: UploadFile = File(...), db: Session = Depends(get_db)):
    ds = dataset_type.lower().strip()
    if ds not in ALLOWED_UPLOAD_TYPES:
        raise HTTPException(status_code=400, detail=f"Unsupported dataset type '{ds}'. Allowed: {sorted(ALLOWED_UPLOAD_TYPES)}")
    if not file.filename or not file.filename.lower().endswith((".xlsx", ".xls")):
        raise HTTPException(status_code=400, detail="Only Excel files (.xlsx, .xls) are supported.")

    settings.upload_path.mkdir(parents=True, exist_ok=True)
    dest = settings.upload_path / f"{ds}.xlsx"
    with open(dest, "wb") as out:
        shutil.copyfileobj(file.file, out)

    df = safe_read_excel(dest)
    mapping, unmapped = infer_schema_mapping(ds, list(df.columns))

    existing = db.query(SchemaMapping).filter(SchemaMapping.dataset_name == ds).first()
    if existing:
        existing.source_file = str(dest)
        existing.mapping_json = json.dumps(mapping)
        existing.unmapped_json = json.dumps(unmapped)
        existing.approved = False
        existing.updated_at = datetime.now(timezone.utc)
    else:
        db.add(SchemaMapping(
            dataset_name=ds,
            source_file=str(dest),
            mapping_json=json.dumps(mapping),
            unmapped_json=json.dumps(unmapped),
            approved=False,
        ))
    db.commit()

    return {
        "dataset": ds,
        "filename": file.filename,
        "rows": int(len(df)),
        "columns": list(df.columns),
        "suggested_mapping": mapping,
        "unmapped_columns": unmapped,
        "message": "Uploaded successfully. Review & approve schema mapping, then re-run pipeline.",
    }


@router.get("/schema-mappings")
def list_schema_mappings(db: Session = Depends(get_db)):
    rows = db.query(SchemaMapping).order_by(SchemaMapping.dataset_name).all()
    return [
        {
            "dataset_name": r.dataset_name,
            "source_file": r.source_file,
            "mapping": json.loads(r.mapping_json or "{}"),
            "unmapped_columns": json.loads(r.unmapped_json or "[]"),
            "approved": r.approved,
            "approved_by": r.approved_by,
            "updated_at": r.updated_at.isoformat() if r.updated_at else None,
        }
        for r in rows
    ]


@router.post("/schema-mappings/approve")
def approve_schema_mapping(payload: SchemaMappingApproveRequest, db: Session = Depends(get_db)):
    row = db.query(SchemaMapping).filter(SchemaMapping.dataset_name == payload.dataset_name).first()
    if not row:
        raise HTTPException(status_code=404, detail="Dataset mapping not found")
    row.mapping_json = json.dumps(payload.mapping)
    row.approved = True
    row.approved_by = payload.approved_by
    row.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"status": "approved", "dataset_name": row.dataset_name}
