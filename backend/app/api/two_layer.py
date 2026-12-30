import json
import threading
import uuid
from datetime import datetime, timezone
from typing import Optional

import pandas as pd
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.database import get_db
from app.db.models import (
    ActiveModelPointer,
    DataUpload,
    MappingProfile,
    ModelCandidate,
    ProductIdentityMapping,
    TwoLayerPipelineJob,
)
from app.pipelines.two_layer_ml import TWO_LAYER_DIR, execute_two_layer_pipeline, save_uploaded_file
from app.schemas.models import (
    IdentityResolveRequest,
    MappingProfileValidateRequest,
    ModelApproveRequest,
)
from app.services.data_store import records_clean

router = APIRouter(prefix="/two-layer", tags=["Two-Layer ML Forecasting"])


@router.post("/uploads")
async def upload_source_file(
    source_system: str = Form(..., description="TALLY or ERP"),
    dataset_type: str = Form(default="sales"),
    branch_scope: str = Form(default="ALL"),
    owner: str = Form(default="SNUSHA Admin"),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    content = await file.read()
    try:
        return save_uploaded_file(
            source_system=source_system,
            dataset_type=dataset_type,
            branch_scope=branch_scope,
            filename=file.filename or "upload.xlsx",
            content_bytes=content,
            owner=owner,
            db=db,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/uploads")
def list_uploads(db: Session = Depends(get_db)):
    rows = db.query(DataUpload).order_by(DataUpload.id.desc()).limit(50).all()
    return [
        {
            "upload_id": r.upload_id,
            "source_system": r.source_system,
            "dataset_type": r.dataset_type,
            "branch_scope": r.branch_scope,
            "filename": r.original_filename,
            "sha256_checksum": r.sha256_checksum[:16] + "...",
            "row_count": r.row_count,
            "date_min": r.date_min,
            "date_max": r.date_max,
            "status": r.status,
            "validation_issues": json.loads(r.validation_issues_json or "[]"),
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


@router.get("/mapping-profiles")
def get_mapping_profiles(db: Session = Depends(get_db)):
    rows = db.query(MappingProfile).order_by(MappingProfile.source_system, MappingProfile.version.desc()).all()
    return [
        {
            "id": r.id,
            "source_system": r.source_system,
            "dataset_type": r.dataset_type,
            "version": r.version,
            "mapping": json.loads(r.mapping_json or "{}"),
            "unmapped_columns": json.loads(r.unmapped_json or "[]"),
            "approved": r.approved,
            "approved_by": r.approved_by,
            "updated_at": r.updated_at.isoformat() if r.updated_at else None,
        }
        for r in rows
    ]


@router.post("/mapping-profiles/validate")
def validate_mapping_profile(payload: MappingProfileValidateRequest, db: Session = Depends(get_db)):
    src = payload.source_system.upper().strip()
    if src not in ("TALLY", "ERP"):
        raise HTTPException(status_code=400, detail="source_system must be TALLY or ERP")
    required_fields = ["date", "product", "qty"]
    missing = [f for f in required_fields if not payload.mapping.get(f)]
    if missing:
        raise HTTPException(status_code=400, detail=f"Missing required canonical mapping(s): {missing}")

    latest = (
        db.query(MappingProfile)
        .filter(MappingProfile.source_system == src, MappingProfile.dataset_type == payload.dataset_type)
        .order_by(MappingProfile.version.desc())
        .first()
    )
    next_ver = (latest.version + 1) if latest else 1
    prof = MappingProfile(
        source_system=src,
        dataset_type=payload.dataset_type,
        version=next_ver,
        mapping_json=json.dumps(payload.mapping),
        approved=payload.approve,
        approved_by=payload.approved_by if payload.approve else None,
    )
    db.add(prof)
    db.commit()
    return {"status": "validated", "source_system": src, "version": next_ver, "approved": payload.approve}


@router.get("/identity-mappings")
def list_identity_mappings(
    mapping_status: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = Query(default=150, le=500),
    db: Session = Depends(get_db),
):
    q = db.query(ProductIdentityMapping)
    if mapping_status:
        q = q.filter(ProductIdentityMapping.mapping_status == mapping_status)
    rows = q.order_by(ProductIdentityMapping.mapping_status, ProductIdentityMapping.item_desc).all()
    if search:
        s = search.lower()
        rows = [r for r in rows if s in r.item_desc.lower() or s in r.canonical_category.lower() or s in r.sku_source.lower()]

    counts = {
        "matched": db.query(ProductIdentityMapping).filter(ProductIdentityMapping.mapping_status == "matched").count(),
        "cold_start": db.query(ProductIdentityMapping).filter(ProductIdentityMapping.mapping_status == "cold_start").count(),
        "needs_review": db.query(ProductIdentityMapping).filter(ProductIdentityMapping.mapping_status == "needs_review").count(),
        "blocked": db.query(ProductIdentityMapping).filter(ProductIdentityMapping.mapping_status == "blocked").count(),
    }
    return {
        "counts": counts,
        "rows": [
            {
                "id": r.id,
                "canonical_product_id": r.canonical_product_id,
                "source_system": r.source_system,
                "sku_source": r.sku_source,
                "barcode_source": r.barcode_source,
                "item_desc": r.item_desc,
                "category_source": r.category_source,
                "canonical_category": r.canonical_category,
                "sub_category": r.sub_category,
                "color": r.color,
                "size": r.size,
                "design": r.design,
                "mapping_status": r.mapping_status,
                "confidence": r.confidence,
                "notes": r.notes,
            }
            for r in rows[:limit]
        ],
    }


@router.post("/identity-mappings/{mapping_id}/resolve")
def resolve_identity_mapping(mapping_id: int, payload: IdentityResolveRequest, db: Session = Depends(get_db)):
    row = db.query(ProductIdentityMapping).filter(ProductIdentityMapping.id == mapping_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Mapping record not found")
    if payload.mapping_status not in ("matched", "cold_start", "needs_review", "blocked"):
        raise HTTPException(status_code=400, detail="Invalid mapping_status")
    row.mapping_status = payload.mapping_status
    if payload.canonical_category:
        row.canonical_category = payload.canonical_category.strip().upper()
    row.confidence = "High" if payload.mapping_status == "matched" else "Low"
    row.notes = payload.notes or f"Reviewed & set to {payload.mapping_status}."
    row.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"status": "resolved", "id": row.id, "mapping_status": row.mapping_status}


@router.post("/pipeline-runs")
def start_pipeline_run(db: Session = Depends(get_db)):
    run_id = f"tl_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    job = TwoLayerPipelineJob(
        pipeline_run_id=run_id,
        status="queued",
        stage="Queued",
        progress_pct=5,
        logs_json=json.dumps([f"[{datetime.now(timezone.utc).strftime('%H:%M:%S')}] Job {run_id} queued."]),
    )
    db.add(job)
    db.commit()

    thread = threading.Thread(target=execute_two_layer_pipeline, args=(run_id,), daemon=True)
    thread.start()
    return {"pipeline_run_id": run_id, "status": "queued"}


@router.get("/pipeline-runs")
def list_pipeline_runs(db: Session = Depends(get_db)):
    rows = db.query(TwoLayerPipelineJob).order_by(TwoLayerPipelineJob.id.desc()).limit(15).all()
    return [
        {
            "pipeline_run_id": r.pipeline_run_id,
            "status": r.status,
            "stage": r.stage,
            "progress_pct": r.progress_pct,
            "logs": json.loads(r.logs_json or "[]"),
            "summary": json.loads(r.summary_json or "{}"),
            "error_message": r.error_message,
            "started_at": r.started_at.isoformat() if r.started_at else None,
            "finished_at": r.finished_at.isoformat() if r.finished_at else None,
        }
        for r in rows
    ]


@router.get("/pipeline-runs/{run_id}")
def get_pipeline_run(run_id: str, db: Session = Depends(get_db)):
    r = db.query(TwoLayerPipelineJob).filter(TwoLayerPipelineJob.pipeline_run_id == run_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Pipeline run not found")
    return {
        "pipeline_run_id": r.pipeline_run_id,
        "status": r.status,
        "stage": r.stage,
        "progress_pct": r.progress_pct,
        "logs": json.loads(r.logs_json or "[]"),
        "summary": json.loads(r.summary_json or "{}"),
        "error_message": r.error_message,
        "started_at": r.started_at.isoformat() if r.started_at else None,
        "finished_at": r.finished_at.isoformat() if r.finished_at else None,
    }


@router.get("/models/candidates")
def get_model_candidates(
    run_id: Optional[str] = None,
    source_layer: Optional[str] = None,
    horizon: Optional[str] = None,
    db: Session = Depends(get_db),
):
    if not run_id:
        latest_job = (
            db.query(TwoLayerPipelineJob)
            .filter(TwoLayerPipelineJob.status == "completed")
            .order_by(TwoLayerPipelineJob.id.desc())
            .first()
        )
        run_id = latest_job.pipeline_run_id if latest_job else None
    if not run_id:
        return {"run_id": None, "candidates": []}

    q = db.query(ModelCandidate).filter(ModelCandidate.pipeline_run_id == run_id)
    if source_layer:
        q = q.filter(ModelCandidate.source_layer == source_layer.upper())
    if horizon:
        q = q.filter(ModelCandidate.horizon == horizon)
    rows = q.order_by(ModelCandidate.source_layer, ModelCandidate.horizon, ModelCandidate.id).all()
    return {
        "run_id": run_id,
        "candidates": [
            {
                "id": r.id,
                "pipeline_run_id": r.pipeline_run_id,
                "candidate_key": r.candidate_key,
                "algorithm_name": r.algorithm_name,
                "source_layer": r.source_layer,
                "horizon": r.horizon,
                "grain": r.grain,
                "wape_pct": r.wape_pct,
                "mae": r.mae,
                "rmse": r.rmse,
                "bias_pct": r.bias_pct,
                "smape_pct": r.smape_pct,
                "accuracy_pct": r.accuracy_pct,
                "sample_size": r.sample_size,
                "validation_window": r.validation_window,
                "is_insufficient_data": r.is_insufficient_data,
                "status": r.status,
                "notes": r.notes,
            }
            for r in rows
        ],
    }


@router.post("/models/{candidate_id}/approve")
def approve_model_candidate(candidate_id: int, payload: ModelApproveRequest, db: Session = Depends(get_db)):
    cand = db.query(ModelCandidate).filter(ModelCandidate.id == candidate_id).first()
    if not cand:
        raise HTTPException(status_code=404, detail="Model candidate not found")
    if cand.is_insufficient_data:
        raise HTTPException(status_code=400, detail="Cannot approve a model marked 'insufficient validation data'.")

    pointer = db.query(ActiveModelPointer).filter(ActiveModelPointer.pointer_key == "default").first()
    prev_id = pointer.model_candidate_id if pointer else None
    prev_name = pointer.algorithm_name if pointer else None
    prev_ver = pointer.version_tag if pointer else None

    # Mark previous production models retired
    db.query(ModelCandidate).filter(ModelCandidate.status == "production").update({"status": "retired"})
    cand.status = "production"

    ver_tag = f"v{datetime.now(timezone.utc).strftime('%Y%m%d')}-{cand.candidate_key}"
    if pointer:
        pointer.previous_model_candidate_id = prev_id
        pointer.previous_algorithm_name = prev_name
        pointer.previous_version_tag = prev_ver
        pointer.model_candidate_id = cand.id
        pointer.algorithm_name = cand.algorithm_name
        pointer.version_tag = ver_tag
        pointer.pipeline_run_id = cand.pipeline_run_id
        pointer.approved_by = payload.approved_by
        pointer.approved_at = datetime.now(timezone.utc)
    else:
        pointer = ActiveModelPointer(
            pointer_key="default",
            model_candidate_id=cand.id,
            algorithm_name=cand.algorithm_name,
            version_tag=ver_tag,
            pipeline_run_id=cand.pipeline_run_id,
            approved_by=payload.approved_by,
        )
        db.add(pointer)
    db.commit()
    return {
        "status": "approved",
        "active_model": {
            "model_candidate_id": cand.id,
            "algorithm_name": cand.algorithm_name,
            "version_tag": ver_tag,
            "approved_by": payload.approved_by,
            "previous_version_tag": prev_ver,
        },
    }


@router.post("/models/rollback")
def rollback_model(db: Session = Depends(get_db)):
    pointer = db.query(ActiveModelPointer).filter(ActiveModelPointer.pointer_key == "default").first()
    if not pointer or not pointer.previous_model_candidate_id:
        raise HTTPException(status_code=400, detail="No previous approved model version available for rollback.")
    prev = db.query(ModelCandidate).filter(ModelCandidate.id == pointer.previous_model_candidate_id).first()
    if not prev:
        raise HTTPException(status_code=404, detail="Previous model record no longer exists.")

    cur_id, cur_name, cur_ver = pointer.model_candidate_id, pointer.algorithm_name, pointer.version_tag
    db.query(ModelCandidate).filter(ModelCandidate.status == "production").update({"status": "retired"})
    prev.status = "production"

    pointer.model_candidate_id = prev.id
    pointer.algorithm_name = prev.algorithm_name
    pointer.version_tag = pointer.previous_version_tag or f"restored-{prev.candidate_key}"
    pointer.previous_model_candidate_id = cur_id
    pointer.previous_algorithm_name = cur_name
    pointer.previous_version_tag = cur_ver
    pointer.approved_at = datetime.now(timezone.utc)
    db.commit()
    return {"status": "rolled_back", "active_model": pointer.algorithm_name, "version_tag": pointer.version_tag}


@router.get("/models/active")
def get_active_model(db: Session = Depends(get_db)):
    p = db.query(ActiveModelPointer).filter(ActiveModelPointer.pointer_key == "default").first()
    if not p:
        return {"active": None}
    return {
        "active": {
            "model_candidate_id": p.model_candidate_id,
            "algorithm_name": p.algorithm_name,
            "version_tag": p.version_tag,
            "pipeline_run_id": p.pipeline_run_id,
            "approved_by": p.approved_by,
            "approved_at": p.approved_at.isoformat() if p.approved_at else None,
            "can_rollback": bool(p.previous_model_candidate_id),
            "previous_version_tag": p.previous_version_tag,
            "previous_algorithm_name": p.previous_algorithm_name,
        }
    }


@router.get("/forecasts")
def get_two_layer_forecasts(
    horizon: str = Query(default="30d"),
    group_by: str = Query(default="CategoryID"),
    branch: Optional[str] = None,
    limit: int = Query(default=100, le=500),
):
    f_path = TWO_LAYER_DIR / "two_layer_forecasts.parquet"
    m_path = TWO_LAYER_DIR / "two_layer_manifest.json"
    if not f_path.exists():
        return {"rows": [], "manifest": {}}

    manifest = json.loads(m_path.read_text(encoding="utf-8")) if m_path.exists() else {}
    df = pd.read_parquet(f_path)
    df = df[df["horizon"] == horizon].copy()
    if branch:
        df = df[df["BranchID"] == branch]

    valid_groups = {
        "CategoryID", "SubcategoryID", "Color", "Size", "Design", "BranchID", "ItemDesc"
    }
    grp = group_by if group_by in valid_groups else "CategoryID"

    agg = df.groupby(grp, as_index=False).agg(
        forecast_qty=("forecast_qty", "sum"),
        forecast_value=("forecast_value", "sum"),
        lower_qty=("lower_qty", "sum"),
        upper_qty=("upper_qty", "sum"),
        recent_qty=("recent_qty", "sum"),
        obs_days=("obs_days", "max"),
    ).sort_values("forecast_value", ascending=False).head(limit)
    agg["confidence"] = agg["obs_days"].map(
        lambda d: "High" if (d >= 8 and horizon != "365d") else ("Medium" if d >= 3 else "Low")
    )
    return {
        "horizon": horizon,
        "group_by": grp,
        "total_qty": round(float(df["forecast_qty"].sum()), 1),
        "total_value": round(float(df["forecast_value"].sum()), 2),
        "manifest": manifest,
        "rows": records_clean(agg.round(2)),
    }


@router.get("/trending")
def get_trending_products(
    level: str = Query(default="product"),  # product | category | subcategory
    branch: Optional[str] = None,
    category: Optional[str] = None,
    limit: int = Query(default=40, le=200),
):
    t_path = TWO_LAYER_DIR / "trending_products.parquet"
    if not t_path.exists():
        return {"level": level, "rows": []}
    df = pd.read_parquet(t_path)
    if branch:
        df = df[df["BranchID"] == branch]
    if category:
        df = df[df["CategoryID"] == category]

    if level == "category":
        agg = df.groupby("CategoryID", as_index=False).agg(
            forecast_qty=("forecast_qty", "sum"),
            forecast_value=("forecast_value", "sum"),
            recent_qty=("recent_qty", "sum"),
            prev_qty=("prev_qty", "sum"),
            trend_score=("trend_score", "mean"),
        )
        agg["momentum_pct"] = (
            ((agg["recent_qty"] - agg["prev_qty"]) / agg["prev_qty"].replace(0, float("nan")) * 100.0)
            .fillna(0.0).clip(-100, 300).round(1)
        )
        agg["why_trending"] = [
            f"30d forecast {q:.1f} units · momentum {m:+.1f}% vs prior baseline."
            for q, m in zip(agg["forecast_qty"], agg["momentum_pct"])
        ]
        agg["confidence"] = "High"
        return {"level": "category", "rows": records_clean(agg.sort_values("trend_score", ascending=False).head(limit).round(2))}

    if level == "subcategory":
        agg = df.groupby(["CategoryID", "SubcategoryID"], as_index=False).agg(
            forecast_qty=("forecast_qty", "sum"),
            forecast_value=("forecast_value", "sum"),
            recent_qty=("recent_qty", "sum"),
            prev_qty=("prev_qty", "sum"),
            trend_score=("trend_score", "mean"),
        )
        agg["momentum_pct"] = (
            ((agg["recent_qty"] - agg["prev_qty"]) / agg["prev_qty"].replace(0, float("nan")) * 100.0)
            .fillna(0.0).clip(-100, 300).round(1)
        )
        agg["why_trending"] = [
            f"30d forecast {q:.1f} units · momentum {m:+.1f}% vs prior baseline."
            for q, m in zip(agg["forecast_qty"], agg["momentum_pct"])
        ]
        agg["confidence"] = "Medium"
        return {"level": "subcategory", "rows": records_clean(agg.sort_values("trend_score", ascending=False).head(limit).round(2))}

    return {
        "level": "product",
        "rows": records_clean(df.sort_values("trend_score", ascending=False).head(limit).round(2)),
    }
