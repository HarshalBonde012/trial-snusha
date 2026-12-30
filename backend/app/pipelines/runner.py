import json
from datetime import datetime, timezone
from typing import Dict

from app.db.database import SessionLocal
from app.db.models import PipelineRun, SchemaMapping
from app.pipelines.d0_d1_ingest import run_d0_d1
from app.pipelines.d2_clean import run_d2
from app.pipelines.d3_analytics import run_d3
from app.pipelines.d4_forecast import run_d4
from app.core.config import settings


def run_full_pipeline() -> Dict[str, dict]:
    """Execute full D0 -> D1 -> D2 -> D3 -> D4 pipeline and record run metadata."""
    db = SessionLocal()
    run_row = PipelineRun(stage="FULL", status="running", started_at=datetime.now(timezone.utc))
    db.add(run_row)
    db.commit()
    db.refresh(run_row)

    try:
        d1_summary = run_d0_d1()

        # Sync schema mappings to DB
        d1_dir = settings.processed_data_path / "d1_schema_mapped"
        for dataset_name in d1_summary.keys():
            schema_file = d1_dir / f"{dataset_name}_schema.json"
            if schema_file.exists():
                meta = json.loads(schema_file.read_text(encoding="utf-8"))
                existing = db.query(SchemaMapping).filter(SchemaMapping.dataset_name == dataset_name).first()
                if existing:
                    existing.source_file = meta["source_file"]
                    existing.mapping_json = json.dumps(meta["mapping"])
                    existing.unmapped_json = json.dumps(meta["unmapped_columns"])
                else:
                    db.add(SchemaMapping(
                        dataset_name=dataset_name,
                        source_file=meta["source_file"],
                        mapping_json=json.dumps(meta["mapping"]),
                        unmapped_json=json.dumps(meta["unmapped_columns"]),
                        approved=True,
                        approved_by="auto-initial",
                    ))
        db.commit()

        d2_summary = run_d2()
        d3_summary = run_d3()
        d4_summary = run_d4()

        result = {
            "status": "completed",
            "run_id": run_row.id,
            "d0_d1": d1_summary,
            "d2": d2_summary,
            "d3": d3_summary,
            "d4": d4_summary,
        }
        run_row.status = "completed"
        run_row.summary_json = json.dumps(result)
        run_row.finished_at = datetime.now(timezone.utc)
        db.commit()
        return result
    except Exception as exc:
        run_row.status = "failed"
        run_row.error_message = f"{type(exc).__name__}: {exc}"
        run_row.finished_at = datetime.now(timezone.utc)
        db.commit()
        raise
    finally:
        db.close()
