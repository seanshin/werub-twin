"""X6 시나리오 라이브러리 — 명명 저장·조회·삭제·A/B 비교. 결과는 SimJob 참조."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Header, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..models import SimJob, SimScenario

router = APIRouter(prefix="/api/v1/scenarios", tags=["scenarios"])


class ScenarioIn(BaseModel):
    name: str
    scenario_type: str
    params: dict = {}
    last_job_id: str | None = None


@router.get("")
def list_scenarios(db: Session = Depends(get_db)) -> dict:
    rows = db.execute(select(SimScenario).order_by(SimScenario.created_at.desc())).scalars().all()
    return {"data": [{"id": s.id, "name": s.name, "scenarioType": s.scenario_type,
                      "params": s.params, "lastJobId": s.last_job_id,
                      "createdAt": s.created_at.isoformat()} for s in rows],
            "meta": {"count": len(rows)}}


@router.post("", status_code=201)
def save_scenario(payload: ScenarioIn, db: Session = Depends(get_db),
                  x_twin_user: str | None = Header(default=None)) -> dict:
    count = db.execute(select(SimScenario)).scalars().all()
    if len(count) >= settings.sim_scenario_max:
        raise HTTPException(status_code=409,
                            detail={"error": {"code": "SCENARIO_LIMIT", "message": f"상한 {settings.sim_scenario_max}"}})
    s = SimScenario(name=payload.name, scenario_type=payload.scenario_type,
                    params=payload.params, last_job_id=payload.last_job_id, created_by=x_twin_user)
    db.add(s)
    db.commit()
    db.refresh(s)
    return {"data": {"id": s.id, "name": s.name}, "meta": {}}


@router.delete("/{scenario_id}")
def delete_scenario(scenario_id: str, db: Session = Depends(get_db),
                    x_twin_user: str | None = Header(default=None),
                    x_twin_role: str | None = Header(default=None)) -> dict:
    s = db.get(SimScenario, scenario_id)
    if not s:
        raise HTTPException(status_code=404, detail={"error": {"code": "NOT_FOUND", "message": "시나리오 없음"}})
    # H3: 소유자(created_by) 또는 관리자만 삭제 — 타 사용자 시나리오 무단 삭제 차단
    if s.created_by and s.created_by != (x_twin_user or "") and (x_twin_role or "").lower() != "admin":
        raise HTTPException(status_code=403, detail={"error": {"code": "FORBIDDEN", "message": "소유자 또는 관리자만 삭제"}})
    db.delete(s)
    db.commit()
    return {"data": {"id": scenario_id, "deleted": True}, "meta": {}}


@router.get("/compare")
def compare(a: str = Query(...), b: str = Query(...), db: Session = Depends(get_db)) -> dict:
    """두 SimJob 결과 델타 — L3: 동일 scenario_type만."""
    ja, jb = db.get(SimJob, a), db.get(SimJob, b)
    if not ja or not jb:
        raise HTTPException(status_code=404, detail={"error": {"code": "JOB_NOT_FOUND", "message": "잡 없음"}})
    if ja.scenario_type != jb.scenario_type:
        raise HTTPException(status_code=422,
                            detail={"error": {"code": "INVALID_COMPARE",
                                              "message": "동일 scenario_type만 비교 가능"}})
    ka = ((ja.result or {}).get("scenario") or {}).get("kpi") or {}
    kb = ((jb.result or {}).get("scenario") or {}).get("kpi") or {}
    delta = {k: round(kb[k] - ka[k], 3) for k in ka
             if isinstance(ka.get(k), (int, float)) and isinstance(kb.get(k), (int, float))}
    return {"data": {"scenarioType": ja.scenario_type, "a": ka, "b": kb, "delta": delta},
            "meta": {"a": a, "b": b}}
