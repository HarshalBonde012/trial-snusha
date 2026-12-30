from fastapi import APIRouter

from app.core.config import settings
from app.services.data_store import store

router = APIRouter()


@router.get("/health")
def health_check():
    manifests = store.manifests()
    return {
        "status": "healthy",
        "application": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "pipeline_ready": bool(manifests.get("d4")),
        "message": "Backend is running successfully",
    }
