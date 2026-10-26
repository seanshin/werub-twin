"""운영 KPI 조회 (Design §8). bed_occupancy는 트윈 상태, 나머지는 HIS 실데이터."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..clients.his import HISClient
from ..db import get_db
from ..models import Twin, TwinState
from .audit import require_admin

router = APIRouter(prefix="/api/v1/kpi", tags=["kpi"])

_METRICS = {"bed_occupancy", "bed_turnover", "avg_stay", "patient_flow",
            "icu_occupancy", "er_wait", "er_load", "or_utilization"}


def _ops_summary(db: Session) -> dict:
    t = db.get(Twin, "ops-summary")
    return (t.current_state or {}) if t else {}


def _bed_count(db: Session, ward: str | None) -> tuple[int, int]:
    beds = db.execute(select(Twin).where(Twin.twin_type == "facility")).scalars().all()
    if ward:
        beds = [b for b in beds if (b.current_state or {}).get("ward") == ward]
    total = len(beds)
    occupied = sum(1 for b in beds if (b.current_state or {}).get("status") in ("OCCUPIED", "occupied"))
    return total, occupied


def _trend_span_days(trends: dict) -> int:
    daily = trends.get("dailyTrends") or []
    dates = sorted(d["date"] for d in daily if d.get("date"))
    if len(dates) >= 2:
        return (datetime.fromisoformat(dates[-1]) - datetime.fromisoformat(dates[0])).days + 1
    return 1


@router.get("/ops")
def ops_kpi(
    metric: str = Query(default="bed_occupancy"),
    ward: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> dict:
    if metric not in _METRICS:
        raise HTTPException(
            status_code=422,
            detail={"error": {"code": "INVALID_METRIC", "message": f"allowed: {sorted(_METRICS)}"}},
        )

    # ICU/ER/OR (ops-summary 트윈 기반)
    if metric in ("icu_occupancy", "er_wait", "er_load", "or_utilization"):
        s = _ops_summary(db)
        if metric == "icu_occupancy":
            icu = s.get("icu", {})
            tot, occ = icu.get("total") or 0, icu.get("occupied") or 0
            val = round(occ / tot, 3) if tot else (round((icu.get("occupancyRate") or 0) / 100, 3))
            return {"data": {"metric": metric, "value": val, "occupied": occ, "total": tot, "unit": "ratio"},
                    "meta": {"source": "HIS-ICU"}}
        if metric == "er_wait":
            return {"data": {"metric": metric, "value": s.get("er", {}).get("avgWait"), "unit": "min"},
                    "meta": {"source": "HIS-ER"}}
        if metric == "er_load":
            er = s.get("er", {})
            return {"data": {"metric": metric, "current": er.get("current"), "total": er.get("total"),
                             "byLevel": er.get("byLevel")}, "meta": {"source": "HIS-ER"}}
        orr = s.get("or", {})
        tot = orr.get("rooms") or 0
        val = round((orr.get("active") or 0) / tot, 3) if tot else 0.0
        return {"data": {"metric": metric, "value": val, "active": orr.get("active"),
                         "rooms": tot, "scheduled": orr.get("scheduled"), "unit": "ratio"},
                "meta": {"source": "HIS-OR"}}

    # 트윈 상태 기반 (실시간 인제스트)
    if metric == "bed_occupancy":
        total, occupied = _bed_count(db, ward)
        value = round(occupied / total, 3) if total else 0.0
        return {"data": {"metric": metric, "value": value, "occupied": occupied,
                         "total": total, "unit": "ratio"}, "meta": {"source": "twin", "ward": ward}}

    # HIS 실데이터 기반
    his = HISClient()
    if metric in ("bed_turnover", "avg_stay"):
        trends = his.admission_trends()
        if metric == "avg_stay":
            return {"data": {"metric": metric, "value": trends.get("avgStayDays"), "unit": "days"},
                    "meta": {"source": "HIS"}}
        # bed_turnover = 퇴원수 / 병상수 / 기간(일)
        total, _ = _bed_count(db, ward)
        days = _trend_span_days(trends)
        discharges = int(trends.get("totalDischarges", 0) or 0)
        value = round(discharges / total / days, 4) if total and days else 0.0
        return {"data": {"metric": metric, "value": value, "discharges": discharges,
                         "beds": total, "window_days": days, "unit": "per_bed_per_day"},
                "meta": {"source": "HIS+twin", "ward": ward}}

    if metric == "patient_flow":
        return {"data": {"metric": metric, **(his.patient_flow() or {})}, "meta": {"source": "HIS"}}

    return {"data": {"metric": metric, "value": None}, "meta": {}}


@router.get("/forecast")
def forecast_kpi(
    metric: str = Query(default="bed_occupancy"),
    horizon: int = Query(default=24, description="시간 단위: 6|12|24"),
) -> dict:
    """X1 운영 단기예측 — 워커가 캐시한 24h 시리즈의 절단 조회 (재계산 없음).

    ★ 운영지표 한정(scope=operational) — 임상 판단 아님. MAPE·학습한계 상시 노출.
    """
    from ..forecast import FORECAST_METRICS, cached_forecast
    if metric not in FORECAST_METRICS:
        raise HTTPException(status_code=422,
                            detail={"error": {"code": "INVALID_METRIC",
                                              "message": f"allowed: {sorted(FORECAST_METRICS)}"}})
    if horizon not in (6, 12, 24):
        raise HTTPException(status_code=422,
                            detail={"error": {"code": "INVALID_HORIZON", "message": "allowed: 6|12|24"}})
    fc = cached_forecast(metric)
    if not fc:
        return {"data": None, "meta": {"reason": "not_ready", "scope": "operational",
                                       "note": "예측 캐시 미생성(워커 첫 산출 대기)"}}
    bins = horizon * 60 // (fc.get("binMinutes") or 15)
    points = (fc.get("points") or [])[:bins]
    eta = fc.get("saturationEta")
    if eta and points and eta > points[-1]["ts"]:
        eta = None  # 절단 범위 밖 ETA는 미표기 (horizon 내 사실만)
    return {"data": {"metric": metric, "horizon": horizon, "generatedAt": fc.get("generatedAt"),
                     "points": points, "saturationEta": eta, "model": fc.get("model"),
                     "mape": fc.get("mape")},
            "meta": {"source": "twin-forecast", "cached": True, "scope": "operational"}}


_DEVICE_METRICS = {"risk_distribution", "inspection_compliance", "status_distribution", "availability"}


@router.get("/devices")
def devices_kpi(
    metric: str = Query(default="risk_distribution"),
    db: Session = Depends(get_db),
) -> dict:
    """기기 트윈 KPI (Phase 2): 위험분포/점검준수율/상태분포."""
    if metric not in _DEVICE_METRICS:
        raise HTTPException(
            status_code=422,
            detail={"error": {"code": "INVALID_METRIC", "message": f"allowed: {sorted(_DEVICE_METRICS)}"}},
        )
    devices = db.execute(select(Twin).where(Twin.twin_type == "device")).scalars().all()
    total = len(devices)
    states = [(d.current_state or {}) for d in devices]

    if metric == "risk_distribution":
        dist = {"low": 0, "medium": 0, "high": 0}
        for s in states:
            lvl = s.get("riskLevel", "low")
            dist[lvl] = dist.get(lvl, 0) + 1
        return {"data": {"metric": metric, "total": total, "distribution": dist},
                "meta": {"source": "twin"}}

    if metric == "inspection_compliance":
        overdue = sum(1 for s in states if s.get("overdueInspection"))
        rate = round(1 - overdue / total, 3) if total else 1.0
        return {"data": {"metric": metric, "total": total, "overdue": overdue,
                         "compliance_rate": rate, "unit": "ratio"}, "meta": {"source": "twin"}}

    if metric == "availability":
        # X8: 가동 비율 = WORKING / total. ⚠️ 상태 스냅샷 비율(가동시간 아님 — 데이터 한계)
        working = sum(1 for s in states if str(s.get("status", "")).upper() in ("WORKING", "IN_USE", "AVAILABLE", "ACTIVE"))
        down = sum(1 for s in states if str(s.get("status", "")).upper() in ("BROKEN", "OUT_OF_SERVICE", "RETIRED"))
        rate = round(working / total, 3) if total else 0.0
        return {"data": {"metric": metric, "total": total, "working": working, "down": down,
                         "availability": rate, "unit": "ratio"},
                "meta": {"source": "twin", "note": "상태 스냅샷 기반 가동 비율(가동시간 아님) — HIS 사용/가동 필드 부재"}}

    # status_distribution
    dist: dict[str, int] = {}
    for s in states:
        st = s.get("status", "UNKNOWN")
        dist[st] = dist.get(st, 0) + 1
    return {"data": {"metric": metric, "total": total, "distribution": dist}, "meta": {"source": "twin"}}


@router.get("/patients")
def patients_kpi(
    metric: str = Query(default="risk_board"),
    db: Session = Depends(get_db),
) -> dict:
    """고위험 환자 보드/히트맵 (Phase 3·X2, 비PHI 파생지표만)."""
    if metric == "risk_heatmap":
        return _risk_heatmap(db)
    if metric != "risk_board":
        raise HTTPException(status_code=422,
                            detail={"error": {"code": "INVALID_METRIC",
                                              "message": "allowed: ['risk_board', 'risk_heatmap']"}})
    pts = db.execute(select(Twin).where(Twin.twin_type == "patient")).scalars().all()
    board = sorted(
        ({"patientRef": (p.current_state or {}).get("patientRef"),
          "bedRef": (p.current_state or {}).get("bedRef"),
          "riskScore": (p.current_state or {}).get("riskScore", 0),
          "riskLevel": (p.current_state or {}).get("riskLevel", "low"),
          "readmissionRisk": (p.current_state or {}).get("readmissionRisk"),
          "complicationRisk": (p.current_state or {}).get("complicationRisk"),
          "aiStatus": (p.current_state or {}).get("aiStatus")}
         for p in pts),
        key=lambda x: x["riskScore"] or 0, reverse=True,
    )
    high = sum(1 for b in board if b["riskLevel"] == "high")
    return {"data": {"metric": metric, "total": len(board), "high": high, "board": board},
            "meta": {"source": "twin", "note": "비PHI 파생지표 — 상세 PHI는 /patients/{ref}/clinical 온디맨드"}}


def _risk_heatmap(db: Session) -> dict:
    """X2: 최근 24h 병동 × 4h버킷 평균 riskScore 히트맵 — 환자 식별자 없는 순수 집계."""
    now = datetime.now(timezone.utc)
    since = now - timedelta(hours=24)
    # bedRef → ward 매핑 (facility 트윈)
    beds = db.execute(select(Twin).where(Twin.twin_type == "facility")).scalars().all()
    bed_ward = {b.twin_id: (b.current_state or {}).get("ward") or "unknown" for b in beds}
    pt_ids = [t.twin_id for t in
              db.execute(select(Twin).where(Twin.twin_type == "patient")).scalars().all()]
    buckets = [since + timedelta(hours=4 * i) for i in range(6)]
    acc: dict[str, list[list[float]]] = {}
    if pt_ids:
        rows = db.execute(select(TwinState)
                          .where(TwinState.twin_id.in_(pt_ids), TwinState.ts >= since)
                          .order_by(TwinState.ts)).scalars().all()
        for r in rows:
            s = r.state or {}
            score = s.get("riskScore")
            if score is None:
                continue
            ward = bed_ward.get(s.get("bedRef") or "", "unknown")
            ts = r.ts if r.ts.tzinfo else r.ts.replace(tzinfo=timezone.utc)
            bi = min(int((ts - since).total_seconds() // (4 * 3600)), 5)
            acc.setdefault(ward, [[] for _ in range(6)])[bi].append(float(score))
    wards = [{"ward": w,
              "values": [round(sum(v) / len(v), 4) if v else None for v in cells]}
             for w, cells in sorted(acc.items())]
    return {"data": {"metric": "risk_heatmap", "bucketHours": 4,
                     "buckets": [b.isoformat() for b in buckets], "wards": wards},
            "meta": {"source": "twin", "note": "병동×4h 평균 riskScore — 비PHI 집계(환자 식별자 없음)"}}


@router.get("/cohort")
def cohort_kpi(db: Session = Depends(get_db)) -> dict:
    """집단(코호트) 트윈 — 병동 계층 위험분포·악화 코호트·임상 부담 시점 집계.
    개별→population health. 비PHI 파생지표만. 환자별 trajectory 계산이 비싸 단기 캐시(슬로무빙 집계)."""
    from ..config import settings
    ttl = settings.kpi_cohort_cache_ttl
    if ttl <= 0:
        return _cohort_payload(db)
    from ..cache import cached
    return cached("kpi:cohort", ttl, lambda: _cohort_payload(db))


def _cohort_payload(db: Session) -> dict:
    pts = db.execute(select(Twin).where(Twin.twin_type == "patient")).scalars().all()
    beds = db.execute(select(Twin).where(Twin.twin_type == "facility")).scalars().all()
    bed_ward = {b.twin_id: (b.current_state or {}).get("ward") or "unknown" for b in beds}
    try:
        from ..risk.trajectory import patient_trajectories
        trajs = patient_trajectories(db, [p.twin_id for p in pts])
    except Exception:  # noqa: BLE001
        trajs = {}

    def _blank() -> dict:
        return {"total": 0, "high": 0, "medium": 0, "low": 0, "_sum": 0.0, "_n": 0, "deteriorating": 0}

    overall, wards = _blank(), {}
    burden = {"readm": [0.0, 0], "comp": [0.0, 0], "cond": [0.0, 0], "meds": [0.0, 0]}
    for p in pts:
        s = p.current_state or {}
        lvl = s.get("riskLevel", "low")
        deter = bool((trajs.get(p.twin_id) or {}).get("deteriorating"))
        w = wards.setdefault(bed_ward.get(s.get("bedRef") or "", "unknown"), _blank())
        for agg in (overall, w):
            agg["total"] += 1
            agg[lvl] = agg.get(lvl, 0) + 1
            if isinstance(s.get("riskScore"), (int, float)):
                agg["_sum"] += float(s["riskScore"])
                agg["_n"] += 1
            if deter:
                agg["deteriorating"] += 1
        for key, sk in (("readm", "readmissionRisk"), ("comp", "complicationRisk"),
                        ("cond", "conditionsCount"), ("meds", "activeMedsCount")):
            if isinstance(s.get(sk), (int, float)):
                burden[key][0] += float(s[sk])
                burden[key][1] += 1

    def _fin(agg: dict) -> dict:
        n, sm = agg.pop("_n"), agg.pop("_sum")
        agg["meanRiskScore"] = round(sm / n, 4) if n else None
        agg["highPct"] = round(agg["high"] / agg["total"], 4) if agg["total"] else 0.0
        return agg

    ward_list = sorted((_fin({**v, "ward": w}) for w, v in wards.items()),
                       key=lambda x: (x["high"], x["highPct"]), reverse=True)
    return {"data": {
        "metric": "cohort", **_fin(overall),
        "burden": {k: (round(v[0] / v[1], 2) if v[1] else None)
                   for k, v in burden.items()},
        "byWard": ward_list,
    }, "meta": {"source": "twin", "note": "병동 계층 비PHI 집계 — 환자 식별자 없음. 상세는 /patients/{ref}/clinical 온디맨드"}}


@router.get("/drift", dependencies=[Depends(require_admin)])
def drift(db: Session = Depends(get_db)) -> dict:
    """거버넌스 §5: 위험분포 드리프트(TwinState 파생위험 PSI). 비PHI 집계·관리자."""
    from ..drift_monitor import compute_drift
    rep = compute_drift(db)
    return {"data": rep, "meta": {"source": "twin", "note": "PSI<0.1 안정·>0.25 유의 · 비PHI"}}


class _BtRecord(BaseModel):
    risk: float          # 예측 확률[0,1] (위험%는 /100)
    obs: int             # 관측 이진(0/1, 호라이즌 시점)
    time: float | None = None    # 생존 시간(Harrell C용, 선택)
    event: int | None = None     # 사건 여부(선택)


class _BacktestReq(BaseModel):
    records: list[_BtRecord]
    model: str | None = None
    horizon: str | None = None


@router.post("/prognostic-backtest", dependencies=[Depends(require_admin)])
def prognostic_backtest(req: _BacktestReq) -> dict:
    """예후 백테스트 하니스(A5) — 외부 결과데이터(예측 risk vs 관측 obs) 백테스트.
    관리자·비PHI 파생·미저장. 실 결과데이터/외부 코호트(KoGES·NHIS) 도착 시 records 투입 →
    즉시 보정·판별·Brier·판정(P2 게이트 해제). risk=확률[0,1](위험%는 /100)."""
    from ..risk.prognostic import backtest
    if len(req.records) < 3:
        raise HTTPException(status_code=422, detail={"error": {
            "code": "TOO_FEW", "message": "최소 3건 필요(검정력은 사건수 의존)"}})
    pred = [r.risk for r in req.records]
    obs = [r.obs for r in req.records]
    has_surv = all(r.time is not None and r.event is not None for r in req.records)
    time = [r.time for r in req.records] if has_surv else None
    event = [r.event for r in req.records] if has_surv else None
    rep = backtest(pred, obs, time=time, event=event, model=req.model, horizon=req.horizon)
    return {"data": rep, "meta": {"source": "prognostic backtest (on-demand)", "stored": False}}


# ── Pulse 생리엔진 예후 What-if (SOUP-18·POC 조건부 채택) ───────────────────────
# 비동기 기전 악화예측·치료 What-if → NEWS2 예측형 격상. 전형환자(대표 state)·관리자·조언적.
# 환자별 정밀 아님(실데이터 캘리브 게이트, FMEA F16). flag off 기본 → 503.
_PULSE_PROFILES = {"adult_male": "StandardMale", "adult_female": "DefaultFemale"}
_PULSE_SCENARIOS = {"hemorrhage", "fluid_resuscitation", "pneumonia"}


class _PulseForecastReq(BaseModel):
    scenario: str                  # hemorrhage | fluid_resuscitation | pneumonia
    severity: float = 0.6          # 0..1
    profile: str = "adult_male"    # adult_male | adult_female
    horizon_s: int = 600
    sample_s: int = 30


def _pulse_actions(scenario: str, severity: float, horizon_s: int) -> list[dict]:
    sev = max(0.0, min(1.0, severity))
    if scenario == "hemorrhage":
        return [{"type": "hemorrhage", "severity": sev, "at_s": 0}]
    if scenario == "pneumonia":
        return [{"type": "pneumonia", "severity": sev, "at_s": 0}]
    # 수액소생: 출혈@0 → 수액(Saline)@horizon/3 — 악화 후 치료 회복 What-if
    return [{"type": "hemorrhage", "severity": sev, "at_s": 0},
            {"type": "fluid", "compound": "Saline", "rate_ml_min": 300.0,
             "bag_volume_ml": 1000.0, "at_s": max(60, horizon_s // 3)}]


@router.post("/pulse-forecast", dependencies=[Depends(require_admin)], status_code=202)
def pulse_forecast(req: _PulseForecastReq, db: Session = Depends(get_db)) -> dict:
    """Pulse 기전 악화예측·치료 What-if(SOUP-18·POC). 비동기 잡 → pollUrl 폴링.
    전형환자(인구통계 대표 state) 기반 · 환자별 정밀 아님 · 관리자 · 조언적 · 진단 아님."""
    from ..config import settings
    from ..db import get_redis
    from ..models import SimJob
    if not settings.pulse_enabled:
        raise HTTPException(status_code=503, detail={"error": {
            "code": "PULSE_DISABLED", "message": "Pulse 엔진 비활성(pulse_enabled=false)"}})
    if req.scenario not in _PULSE_SCENARIOS:
        raise HTTPException(status_code=422, detail={"error": {
            "code": "BAD_SCENARIO", "message": f"미지원 시나리오 '{req.scenario}'"}})
    state = _PULSE_PROFILES.get(req.profile)
    if state is None:
        raise HTTPException(status_code=422, detail={"error": {
            "code": "BAD_PROFILE", "message": f"미지원 프로필 '{req.profile}'"}})
    horizon = max(60, min(int(req.horizon_s), settings.pulse_max_horizon_s))  # 상한(FMEA F19)
    sample = max(5, min(int(req.sample_s), horizon))
    params = {
        "engine": "pulse", "scenario": req.scenario, "state": state,
        "actions": _pulse_actions(req.scenario, req.severity, horizon),
        "duration_s": horizon, "sample_s": sample,
    }
    job = SimJob(scenario_type="pulse_forecast", params=params, status="queued")
    db.add(job)
    db.commit()
    db.refresh(job)
    get_redis().lpush(settings.sim_queue_key, job.job_id)
    return {"data": {"jobId": job.job_id, "status": job.status,
                     "pollUrl": f"/api/v1/kpi/pulse-forecast/{job.job_id}"},
            "meta": {"engine": "pulse", "scenario": req.scenario, "horizonS": horizon,
                     "note": "전형환자 기전 What-if · 비동기 · 환자별 정밀 아님 · 조언적"}}


@router.get("/pulse-forecast/{job_id}", dependencies=[Depends(require_admin)])
def pulse_forecast_status(job_id: str, db: Session = Depends(get_db)) -> dict:
    """Pulse 예후 잡 폴링. done이면 result(vitals 궤적 + NEWS2 시계열)."""
    from ..models import SimJob
    job = db.get(SimJob, job_id)
    if not job or job.scenario_type != "pulse_forecast":
        raise HTTPException(status_code=404, detail={"error": {
            "code": "NOT_FOUND", "message": "Pulse 예후 잡 없음"}})
    data = {"jobId": job.job_id, "status": job.status, "progress": job.progress}
    if job.status == "done":
        data["result"] = job.result
    elif job.status == "failed":
        data["error"] = job.error
    return {"data": data, "meta": {"source": "pulse forecast (async)", "stored": "job"}}
