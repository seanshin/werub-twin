"""What-if 시뮬레이션 잡 API (Design §4.4). 잡은 worker가 처리."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db, get_redis
from ..models import SimJob
from ..schemas import OrganSim, SimCreate, SimJobOut

router = APIRouter(prefix="/api/v1/simulations", tags=["simulations"])

_ALLOWED = {"bed_capacity", "er_staffing",
            "or_capacity", "er_surge", "ward_transfer", "or_optimize",  # P2 X6
            "maint_schedule"}  # P3 X8


@router.get("/calibration")
def get_calibration(scenario_type: str = "bed_capacity") -> dict:
    """현재 HIS 실데이터 기반 DES 캘리브레이션 미리보기 (GAP G1)."""
    from ..sim.calibration import calibrate

    params, meta = calibrate(scenario_type)
    return {"data": {"params": params, "meta": meta}, "meta": {}}


@router.get("/er-staffing/sweep")
def er_staffing_sweep(
    min_servers: int = Query(default=2, ge=1, le=20),
    max_servers: int = Query(default=8, ge=1, le=30),
    sla_p95: float = Query(default=60.0, gt=0),
) -> dict:
    """ER 인력 최적화: 캘리브레이션 → 인력별 대기 + SLA 충족 최소 인력. (TTL 캐시 120s)"""
    from ..cache import cached

    def _c() -> dict:
        from ..sim.calibration import calibrate
        from ..sim.des import run_er_sweep
        params, meta = calibrate("er_staffing")
        servers = list(range(min_servers, max(min_servers, max_servers) + 1))
        out = run_er_sweep(params.get("er_arrival_per_hour", 3.0), params.get("er_service_min_mean", 40.0),
                           servers, sla_p95_min=sla_p95)
        out["calibration"] = meta.get("derived")
        return out

    return {"data": cached(f"ersweep:{min_servers}:{max_servers}:{sla_p95}", 120, _c), "meta": {"source": "HIS-ER", "cached": True}}


@router.get("/bed-capacity/sweep")
def bed_capacity_sweep(
    min_beds: int = Query(default=10, ge=1, le=1000),
    max_beds: int = Query(default=60, ge=1, le=2000),
    step: int = Query(default=5, ge=1, le=100),
    sla_wait_h: float = Query(default=4.0, gt=0),
) -> dict:
    """병상 증설 최적화: 캘리브레이션 → 병상수별 점유·대기 + SLA 충족 최소 병상. (TTL 캐시 120s)"""
    from ..cache import cached

    def _c() -> dict:
        from ..sim.calibration import calibrate
        from ..sim.des import run_bed_sweep
        params, meta = calibrate("bed_capacity")
        beds = list(range(min_beds, max(min_beds, max_beds) + 1, step))
        out = run_bed_sweep(params.get("arrival_per_hour", 4.0), params.get("los_hours_mean", 72.0),
                            beds, sla_wait_h=sla_wait_h)
        out["calibration"] = meta.get("derived")
        return out

    return {"data": cached(f"bedsweep:{min_beds}:{max_beds}:{step}:{sla_wait_h}", 120, _c), "meta": {"source": "HIS-bed", "cached": True}}


_ORGAN_MODELS = ("cardiovascular", "cardiac_ap", "respiratory", "renal_pk")


@router.post("/organ")
def organ_simulation(payload: OrganSim) -> dict:
    """장기/생체 0D 시뮬 PoC (Phase 4·E6 다장기): 심혈관·심장전기·호흡·신장약동학 + what-if."""
    from ..sim.organ import simulate

    if payload.model not in _ORGAN_MODELS:
        raise HTTPException(status_code=422,
                            detail={"error": {"code": "INVALID_MODEL", "message": "|".join(_ORGAN_MODELS)}})
    base = simulate(payload.model, payload.params)
    out: dict = {"base": base}
    if payload.whatif:
        wf = simulate(payload.model, {**payload.params, **payload.whatif})
        out["whatif"] = wf
        out["delta"] = {k: round(wf[k] - base[k], 2) for k in base
                        if isinstance(base.get(k), (int, float)) and isinstance(wf.get(k), (int, float))}
    return {"data": out, "meta": {"note": "0D 생체모델 PoC(CPU) — GPU 확보 시 openCARP/CFD로 확장"}}


def _validate_params(scenario_type: str, params: dict) -> None:
    """자원 고갈 방어(H1/H2) — 잡 입력 상한 검증(워커 행·OOM 차단)."""
    p = params or {}
    h = p.get("horizon_hours")
    if h is not None and (not isinstance(h, (int, float)) or h > settings.sim_max_horizon_hours or h < 0):
        raise HTTPException(status_code=422, detail={"error": {"code": "HORIZON_TOO_LARGE",
                            "message": f"horizon_hours ≤ {settings.sim_max_horizon_hours}"}})
    for k in ("arrival_per_hour", "er_arrival_per_hour", "case_per_hour"):
        a = p.get(k)
        if a is not None and (not isinstance(a, (int, float)) or a > settings.sim_max_arrival_per_hour or a < 0):
            raise HTTPException(status_code=422, detail={"error": {"code": "ARRIVAL_TOO_HIGH",
                                "message": f"{k} ≤ {settings.sim_max_arrival_per_hour}"}})
    if scenario_type == "or_optimize":
        cases, rooms = p.get("cases") or [], p.get("rooms") or []
        if len(cases) > settings.or_max_cases or len(rooms) > settings.or_max_rooms:
            raise HTTPException(status_code=422, detail={"error": {"code": "MODEL_TOO_LARGE",
                                "message": f"cases ≤ {settings.or_max_cases}, rooms ≤ {settings.or_max_rooms}"}})


@router.post("", status_code=status.HTTP_202_ACCEPTED)
def create_simulation(payload: SimCreate, db: Session = Depends(get_db)) -> dict:
    if payload.scenario_type not in _ALLOWED:
        raise HTTPException(
            status_code=422,
            detail={"error": {"code": "INVALID_SCENARIO", "message": f"allowed: {sorted(_ALLOWED)}"}},
        )
    _validate_params(payload.scenario_type, payload.params)
    job = SimJob(scenario_type=payload.scenario_type, params=payload.params, status="queued")
    db.add(job)
    db.commit()
    db.refresh(job)
    get_redis().lpush(settings.sim_queue_key, job.job_id)
    return {"data": {"job_id": job.job_id, "status": job.status}, "meta": {}}


@router.get("/{job_id}")
def get_simulation(job_id: str, db: Session = Depends(get_db)) -> dict:
    job = db.get(SimJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail={"error": {"code": "SIM_JOB_NOT_FOUND", "message": job_id}})
    return {"data": SimJobOut.model_validate(job).model_dump(), "meta": {}}
