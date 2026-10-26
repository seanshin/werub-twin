"""X5 운영 브리핑 조회·내보내기 — {admin, clinician} 게이트(간호 제외, 운영 도구). 비PHI."""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from ..briefing import build_briefing, render_csv, render_markdown
from ..db import get_db, get_redis

router = APIRouter(prefix="/api/v1/briefing", tags=["briefing"])


def require_ops_role(x_twin_role: str | None = Header(default=None)) -> str:
    role = (x_twin_role or "clinician").lower()
    if role not in ("admin", "clinician", "doctor"):
        raise HTTPException(status_code=403,
                            detail={"error": {"code": "FORBIDDEN", "message": "운영 브리핑은 의료진/관리자 전용"}})
    return role


@router.get("")
def get_briefing(db: Session = Depends(get_db), _: str = Depends(require_ops_role),
                 window: str = Query(default="24h")) -> dict:
    if window == "24h":
        cached = get_redis().get("twin:briefing:latest")
        if cached:
            return {"data": json.loads(cached), "meta": {"source": "cache"}}
    return {"data": build_briefing(db, window=window), "meta": {"source": "live"}}


@router.get("/export", response_class=PlainTextResponse)
def export_briefing(db: Session = Depends(get_db), _: str = Depends(require_ops_role),
                    window: str = Query(default="24h"), format: str = Query(default="md")) -> str:
    b = build_briefing(db, window=window)
    if format == "csv":
        return render_csv(b)
    if format == "md":
        return render_markdown(b)
    raise HTTPException(status_code=422, detail={"error": {"code": "INVALID_FORMAT", "message": "md|csv"}})
