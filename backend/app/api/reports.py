import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models import SavedReportTemplate
from app.schemas.models import CustomReportRequest, ReportTemplateCreateRequest
from app.services.report_service import (
    DATASET_LABELS,
    build_custom_report,
    export_excel_report,
    export_pdf_report,
    get_dataset_df,
)

router = APIRouter(prefix="/reports", tags=["Reports"])


@router.get("/datasets")
def list_datasets(db: Session = Depends(get_db)):
    out = []
    for key, label in DATASET_LABELS.items():
        df = get_dataset_df(key, db)
        out.append({
            "key": key,
            "label": label,
            "columns": list(df.columns) if not df.empty else [],
            "row_count": int(len(df)),
        })
    return out


@router.post("/custom")
def custom_report_preview(payload: CustomReportRequest, db: Session = Depends(get_db)):
    return build_custom_report(payload.dataset, payload.columns, payload.filters, payload.limit, db)


@router.get("/templates")
def list_templates(db: Session = Depends(get_db)):
    rows = db.query(SavedReportTemplate).order_by(SavedReportTemplate.id.desc()).all()
    return [
        {
            "id": r.id,
            "name": r.name,
            "dataset": r.dataset,
            "columns": json.loads(r.columns_json or "[]"),
            "filters": json.loads(r.filters_json or "{}"),
            "created_by": r.created_by,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


@router.post("/templates")
def create_template(payload: ReportTemplateCreateRequest, db: Session = Depends(get_db)):
    tpl = SavedReportTemplate(
        name=payload.name.strip(),
        dataset=payload.dataset.strip().lower(),
        columns_json=json.dumps(payload.columns),
        filters_json=json.dumps(payload.filters),
    )
    db.add(tpl)
    db.commit()
    db.refresh(tpl)
    return {"id": tpl.id, "name": tpl.name, "dataset": tpl.dataset, "columns": payload.columns}


@router.delete("/templates/{template_id}")
def delete_template(template_id: int, db: Session = Depends(get_db)):
    tpl = db.query(SavedReportTemplate).filter(SavedReportTemplate.id == template_id).first()
    if not tpl:
        raise HTTPException(status_code=404, detail="Template not found")
    db.delete(tpl)
    db.commit()
    return {"deleted": True, "id": template_id}


@router.get("/export/excel")
def download_excel(
    dataset: Optional[str] = None,
    columns: Optional[str] = Query(default=None, description="Comma-separated column names"),
    db: Session = Depends(get_db),
):
    col_list = [c.strip() for c in columns.split(",") if c.strip()] if columns else None
    content = export_excel_report(db, dataset=dataset, columns=col_list)
    filename = f"snusha_{dataset or 'executive'}_report.xlsx"
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/export/pdf")
def download_pdf(db: Session = Depends(get_db)):
    content = export_pdf_report(db)
    return Response(
        content=content,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="snusha_executive_report.pdf"'},
    )
