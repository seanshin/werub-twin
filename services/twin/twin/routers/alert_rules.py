"""X4 알림 라우팅 관리 — 규칙·채널 CRUD + 발송 이력 (관리자 전용, 비PHI)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import AlertChannel, AlertDispatch, AlertRule

router = APIRouter(prefix="/api/v1", tags=["alert-rules"])


def require_admin(x_twin_role: str | None = Header(default=None)) -> str:
    if (x_twin_role or "").lower() != "admin":
        raise HTTPException(status_code=403,
                            detail={"error": {"code": "FORBIDDEN", "message": "알림 라우팅은 관리자 전용"}})
    return x_twin_role


class RuleIn(BaseModel):
    name: str
    enabled: bool = True
    match_type: str = "*"
    match_severity: str = "*"
    channels: list[str] = []
    escalate_after_min: int | None = None
    escalate_channels: list[str] | None = None
    dedup_window_min: int = 30
    quiet_hours: dict | None = None


class ChannelIn(BaseModel):
    name: str
    kind: str = "apprise_url"
    target: str           # .env 참조키 (예: TWIN_CH_SLACK)
    enabled: bool = True


def _rule_out(r: AlertRule) -> dict:
    return {"id": r.id, "name": r.name, "enabled": r.enabled, "matchType": r.match_type,
            "matchSeverity": r.match_severity, "channels": r.channels, "escalateAfterMin": r.escalate_after_min,
            "escalateChannels": r.escalate_channels, "dedupWindowMin": r.dedup_window_min,
            "quietHours": r.quiet_hours}


@router.get("/alert-rules")
def list_rules(db: Session = Depends(get_db), _: str = Depends(require_admin)) -> dict:
    rows = db.execute(select(AlertRule)).scalars().all()
    return {"data": [_rule_out(r) for r in rows], "meta": {"count": len(rows)}}


@router.post("/alert-rules", status_code=201)
def create_rule(payload: RuleIn, db: Session = Depends(get_db), _: str = Depends(require_admin)) -> dict:
    r = AlertRule(**payload.model_dump())
    db.add(r)
    db.commit()
    db.refresh(r)
    return {"data": _rule_out(r), "meta": {}}


@router.put("/alert-rules/{rule_id}")
def update_rule(rule_id: str, payload: RuleIn, db: Session = Depends(get_db),
                _: str = Depends(require_admin)) -> dict:
    r = db.get(AlertRule, rule_id)
    if not r:
        raise HTTPException(status_code=404, detail={"error": {"code": "NOT_FOUND", "message": "규칙 없음"}})
    for k, v in payload.model_dump().items():
        setattr(r, k, v)
    db.commit()
    db.refresh(r)
    return {"data": _rule_out(r), "meta": {}}


@router.delete("/alert-rules/{rule_id}")
def delete_rule(rule_id: str, db: Session = Depends(get_db), _: str = Depends(require_admin)) -> dict:
    r = db.get(AlertRule, rule_id)
    if not r:
        raise HTTPException(status_code=404, detail={"error": {"code": "NOT_FOUND", "message": "규칙 없음"}})
    db.delete(r)
    db.commit()
    return {"data": {"id": rule_id, "deleted": True}, "meta": {}}


@router.get("/alert-channels")
def list_channels(db: Session = Depends(get_db), _: str = Depends(require_admin)) -> dict:
    rows = db.execute(select(AlertChannel)).scalars().all()
    # target(.env 참조키)만 노출, 실 URL 미노출
    return {"data": [{"name": c.name, "kind": c.kind, "target": c.target, "enabled": c.enabled} for c in rows],
            "meta": {"count": len(rows)}}


@router.post("/alert-channels", status_code=201)
def upsert_channel(payload: ChannelIn, db: Session = Depends(get_db), _: str = Depends(require_admin)) -> dict:
    c = db.get(AlertChannel, payload.name)
    if c:
        c.kind, c.target, c.enabled = payload.kind, payload.target, payload.enabled
    else:
        c = AlertChannel(**payload.model_dump())
        db.add(c)
    db.commit()
    return {"data": {"name": payload.name}, "meta": {}}


@router.delete("/alert-channels/{name}")
def delete_channel(name: str, db: Session = Depends(get_db), _: str = Depends(require_admin)) -> dict:
    c = db.get(AlertChannel, name)
    if not c:
        raise HTTPException(status_code=404, detail={"error": {"code": "NOT_FOUND", "message": "채널 없음"}})
    db.delete(c)
    db.commit()
    return {"data": {"name": name, "deleted": True}, "meta": {}}


@router.get("/alert-rules/dispatches")
def list_dispatches(db: Session = Depends(get_db), _: str = Depends(require_admin),
                    limit: int = Query(default=100, le=1000)) -> dict:
    rows = db.execute(select(AlertDispatch).order_by(AlertDispatch.ts.desc()).limit(limit)).scalars().all()
    return {"data": [{"ts": d.ts.isoformat(), "alertKey": d.alert_key, "alertType": d.alert_type,
                      "severity": d.severity, "ruleName": d.rule_name, "channels": d.channels,
                      "result": d.result, "escalated": d.escalated} for d in rows],
            "meta": {"count": len(rows), "note": "비PHI — 알림 키·유형만, 채널 URL 미기록"}}
