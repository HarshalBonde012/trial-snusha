import json

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models import ChatLog
from app.schemas.models import ChatRequest
from app.services.ai_service import answer_question

router = APIRouter(prefix="/chat", tags=["AI Assistant"])


@router.post("")
def chat(payload: ChatRequest, db: Session = Depends(get_db)):
    return answer_question(payload.question, payload.mode, payload.user_email or "anonymous", db)


@router.get("/logs")
def chat_logs(
    only_unanswered: bool = False,
    limit: int = Query(default=50, le=200),
    db: Session = Depends(get_db),
):
    q = db.query(ChatLog)
    if only_unanswered:
        q = q.filter(ChatLog.answered == False)  # noqa: E712
    rows = q.order_by(ChatLog.id.desc()).limit(limit).all()
    return [
        {
            "id": r.id,
            "user_email": r.user_email,
            "mode": r.mode,
            "question": r.question,
            "answer": r.answer,
            "answered": r.answered,
            "sources": json.loads(r.sources_json or "[]"),
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]
