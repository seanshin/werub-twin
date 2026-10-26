"""알림 라이프사이클 (E3) — 활성 조회·확인(ack)·해소. 고위험 기기·환자·NEWS2·ER."""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from ..alerts import active_alerts, reconcile_alerts
from ..db import get_db, get_redis
from ..models import AlertState

router = APIRouter(prefix="/api/v1/alerts", tags=["alerts"])


def _bump_events() -> None:
    """X3: ack/resolve 즉시 SSE 반영 — 변경감지 버전키 증가(실패는 무해)."""
    try:
        get_redis().incr("twin:events:ver")
    except Exception:  # noqa: BLE001
        pass


@router.get("")
def list_alerts(db: Session = Depends(get_db), refresh: bool = False) -> dict:
    """미해소 알림(상태 포함). refresh=true면 현재 알림과 동기화 후 반환."""
    if refresh:
        reconcile_alerts(db)
    a = active_alerts(db)
    return {"data": a, "meta": {"count": len(a),
                                "high": sum(1 for x in a if x["severity"] == "high"),
                                "acked": sum(1 for x in a if x["status"] == "acked")}}


_audit = logging.getLogger("twin.audit")


def _require_identity(x_twin_user: str | None) -> str:
    """알림 상태 변경(환자안전 직결)은 **신원 필수** — 익명 무인가 ack/resolve 차단.
    신원 서명(A1/A2)으로 x_twin_user가 신뢰 가능해졌으므로 유효한 게이트."""
    if not x_twin_user:
        raise HTTPException(status_code=403, detail={"error": {"code": "IDENTITY_REQUIRED",
                            "message": "알림 상태 변경은 의료진 신원 필요(HIS 경유 접근)"}})
    return x_twin_user


@router.post("/{key}/ack")
def ack_alert(key: str, db: Session = Depends(get_db), x_twin_user: str | None = Header(default=None)) -> dict:
    uid = _require_identity(x_twin_user)
    st = db.get(AlertState, key)
    if not st:
        raise HTTPException(status_code=404, detail={"error": {"code": "NOT_FOUND", "message": "알림 없음"}})
    st.status, st.acked_by, st.acked_at = "acked", uid, datetime.now(timezone.utc)
    db.commit()
    _audit.info("ALERT_ACK key=%s by=%s", key, uid)
    _bump_events()
    return {"data": {"key": key, "status": "acked", "ackedBy": st.acked_by}, "meta": {}}


@router.post("/{key}/resolve")
def resolve_alert(key: str, db: Session = Depends(get_db), x_twin_user: str | None = Header(default=None)) -> dict:
    uid = _require_identity(x_twin_user)
    st = db.get(AlertState, key)
    if not st:
        raise HTTPException(status_code=404, detail={"error": {"code": "NOT_FOUND", "message": "알림 없음"}})
    st.status, st.resolved_at = "resolved", datetime.now(timezone.utc)
    db.commit()
    _audit.info("ALERT_RESOLVE key=%s by=%s", key, uid)   # 행위자 감사(이전엔 미기록)
    _bump_events()
    return {"data": {"key": key, "status": "resolved"}, "meta": {}}
