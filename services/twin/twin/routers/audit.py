"""감사 대시보드 API (E7) — PHI_ACCESS 영속 로그 조회·필터·내보내기(ATNA/CSV).

접근 통제: 관리자(role=admin) 전용. role은 프록시가 세션→X-Twin-Role 헤더로 전달.
하이브리드 PHI: 감사 로그는 접근 사실(누가·언제·무엇)만, 임상 페이로드 미저장.
"""
from __future__ import annotations

import logging
from datetime import datetime

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..audit import to_atna, to_csv
from ..db import get_db
from ..models import AuditLog

router = APIRouter(prefix="/api/v1/audit", tags=["audit"])
audit = logging.getLogger("twin.audit")


def require_admin(x_twin_role: str | None = Header(default=None)) -> str:
    """관리자 게이트 — 감사 로그는 PHI 접근 이력이므로 관리자만 열람."""
    if (x_twin_role or "").lower() != "admin":
        raise HTTPException(status_code=403,
                            detail={"error": {"code": "FORBIDDEN", "message": "감사 로그는 관리자 전용"}})
    return x_twin_role


def _parse_dt(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        raise HTTPException(status_code=422,
                            detail={"error": {"code": "BAD_DATETIME", "message": f"ISO8601 필요: {s}"}})


def _row(a: AuditLog) -> dict:
    return {"id": a.id, "ts": a.ts.isoformat() if a.ts else None, "actor_uid": a.actor_uid,
            "actor_role": a.actor_role, "action": a.action, "resource": a.resource,
            "endpoint": a.endpoint, "source_ip": a.source_ip}


def _filtered(stmt, actor: str | None, resource: str | None, endpoint: str | None,
              action: str | None, since: datetime | None, until: datetime | None):
    if actor:
        stmt = stmt.where(AuditLog.actor_uid == actor)
    if resource:
        stmt = stmt.where(AuditLog.resource.ilike(f"%{resource}%"))
    if endpoint:
        stmt = stmt.where(AuditLog.endpoint == endpoint)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if since:
        stmt = stmt.where(AuditLog.ts >= since)
    if until:
        stmt = stmt.where(AuditLog.ts <= until)
    return stmt


@router.get("/logs", dependencies=[Depends(require_admin)])
def list_logs(
    db: Session = Depends(get_db),
    actor: str | None = None, resource: str | None = None, endpoint: str | None = None,
    action: str | None = None, since: str | None = None, until: str | None = None,
    limit: int = Query(default=100, ge=1, le=500), offset: int = Query(default=0, ge=0),
) -> dict:
    """감사 로그 조회(필터·페이지네이션). ts 내림차순."""
    s, u = _parse_dt(since), _parse_dt(until)
    base = _filtered(select(AuditLog), actor, resource, endpoint, action, s, u)
    total = db.scalar(_filtered(select(func.count(AuditLog.id)), actor, resource, endpoint, action, s, u)) or 0
    rows = db.scalars(base.order_by(AuditLog.ts.desc()).limit(limit).offset(offset)).all()
    return {"data": [_row(a) for a in rows], "meta": {"total": int(total), "limit": limit, "offset": offset}}


@router.get("/stats", dependencies=[Depends(require_admin)])
def stats(db: Session = Depends(get_db), since: str | None = None, until: str | None = None) -> dict:
    """감사 요약 — 총건수·actor별·resource(prefix)별·endpoint별 상위 집계(대시보드 카드)."""
    s, u = _parse_dt(since), _parse_dt(until)
    f = lambda st: _filtered(st, None, None, None, None, s, u)  # noqa: E731
    total = db.scalar(f(select(func.count(AuditLog.id)))) or 0

    def _top(col, n=10):
        rows = db.execute(f(select(col, func.count(AuditLog.id)).group_by(col))
                          .order_by(func.count(AuditLog.id).desc()).limit(n)).all()
        return [{"key": k if k is not None else "—", "count": int(c)} for k, c in rows]

    return {"data": {"total": int(total), "by_actor": _top(AuditLog.actor_uid),
                     "by_endpoint": _top(AuditLog.endpoint), "by_role": _top(AuditLog.actor_role)},
            "meta": {}}


@router.get("/anomalies", dependencies=[Depends(require_admin)])
def anomalies(db: Session = Depends(get_db)) -> dict:
    """X9 현재 감사 이상 목록 — actor·패턴·카운트(비PHI, 관리자 전용)."""
    from ..audit_anomaly import detect
    items = detect(db)
    return {"data": items, "meta": {"count": len(items),
                                    "note": "규칙기반 이상탐지 — resource 본문 미포함, actor·집계만"}}


class _LegalQ(BaseModel):
    question: str


@router.post("/legal", dependencies=[Depends(require_admin)])
def legal_ask(q: _LegalQ) -> dict:
    """규제/거버넌스 자문 — 의료법 RAG(법령 3단비교 + 고시 벡터검색). 관리자 전용·비PHI·온디맨드.
    IEC 62304/SaMD 준비, 동의·기록·개인정보 적법성 질의. AI medical-law/ask 위임."""
    question = (q.question or "").strip()
    if len(question) < 4:
        raise HTTPException(status_code=400, detail={"error": {"code": "BAD_QUERY", "message": "질문이 너무 짧습니다"}})
    audit.info("GOVERNANCE resource=medical-law endpoint=legal-ask")
    from ..clients.ai import AIClient
    from ..errors import ext_error
    try:
        r = AIClient().medical_law_ask(question)
    except Exception as e:  # noqa: BLE001
        raise ext_error("AI_LAW_ERROR", e)
    return {"data": {"answer": r.get("answer"), "citations": r.get("citations") or [],
                     "legalBasis": r.get("legal_basis"), "ragUsed": r.get("rag_used"),
                     "model": r.get("model"),
                     "disclaimer": r.get("disclaimer", "법률 참고용 · 법적 자문 대체 아님")},
            "meta": {"source": "AI medical-law RAG (on-demand)", "stored": False}}


@router.get("/export", dependencies=[Depends(require_admin)])
def export(
    db: Session = Depends(get_db), format: str = Query(default="csv", pattern="^(csv|atna)$"),
    actor: str | None = None, resource: str | None = None, endpoint: str | None = None,
    action: str | None = None, since: str | None = None, until: str | None = None,
    limit: int = Query(default=5000, ge=1, le=50000),
) -> PlainTextResponse:
    """감사 로그 내보내기 — CSV(SIEM/스프레드시트) 또는 ATNA XML(IHE 감사 상호운용)."""
    s, u = _parse_dt(since), _parse_dt(until)
    base = _filtered(select(AuditLog), actor, resource, endpoint, action, s, u)
    rows = [_row(a) for a in db.scalars(base.order_by(AuditLog.ts.desc()).limit(limit)).all()]
    if format == "atna":
        body, ct, fn = to_atna(rows), "application/xml", "twin-audit.atna.xml"
    else:
        body, ct, fn = to_csv(rows), "text/csv", "twin-audit.csv"
    return PlainTextResponse(body, media_type=ct,
                             headers={"Content-Disposition": f'attachment; filename="{fn}"'})
