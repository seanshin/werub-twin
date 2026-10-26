"""X1 운영 단기예측 — 합성 시리즈 학습·폴백·클램프·API·알림 (비PHI 단언 포함)."""
import json
import math
from datetime import datetime, timedelta, timezone

import numpy as np


def _seed_ops_states(days: float, period_min: int = 15, base: float = 0.7, amp: float = 0.15,
                     trend: float = 0.0):
    """ops-summary 트윈 + 일 주기 사인 점유율 시계열 시드.
    trend>0이면 전 구간 선형 상승(0→trend) 추가 — 포화 예측을 위상 무관·결정적으로(시각 의존 제거)."""
    from twin.db import SessionLocal
    from twin.models import Twin, TwinState
    now = datetime.now(timezone.utc)
    start = now - timedelta(days=days)
    n = int(days * 24 * 60 / period_min)
    with SessionLocal() as db:
        if db.get(Twin, "ops-summary") is None:
            db.add(Twin(twin_id="ops-summary", twin_type="ops", model="ops.v1"))
        for i in range(n):
            ts = start + timedelta(minutes=period_min * i)
            drift = trend * (i / (n - 1)) if (trend and n > 1) else 0.0
            occ = base + amp * math.sin(2 * math.pi * (ts.hour * 60 + ts.minute) / 1440) + drift
            occ = max(0.0, min(1.0, occ))
            state = {"beds": {"total": 40, "occupied": round(occ * 40), "occupancyRate": round(occ, 4)},
                     "icu": {"total": 8, "occupied": 6},
                     "er": {"avgWait": 30 + 10 * math.sin(2 * math.pi * ts.hour / 24)}}
            db.add(TwinState(twin_id="ops-summary", ts=ts, state=state))
        db.commit()
    return now


def test_forecast_holt_winters_shape_and_clamp(client):
    from twin.db import SessionLocal
    from twin.forecast import compute_forecast
    _seed_ops_states(days=4)
    with SessionLocal() as db:
        fc = compute_forecast(db, "bed_occupancy")
    assert fc["model"]["name"] == "holt-winters-additive"
    assert fc["model"]["insufficientHistory"] is False
    assert len(fc["points"]) == 96  # 24h × 15min
    for p in fc["points"]:
        assert 0.0 <= p["lo"] <= p["value"] <= p["hi"] <= 1.0  # ratio 클램프
    # 합성 사인(±0.15) 기준 합리적 예측 범위
    assert 0.3 <= fc["points"][0]["value"] <= 1.0
    assert fc["mape"] is not None and fc["mape"] < 50


def test_forecast_naive_fallback_short_history(client):
    from twin.db import SessionLocal
    from twin.forecast import compute_forecast
    _seed_ops_states(days=0.5)  # < forecast_min_days(2일)
    with SessionLocal() as db:
        fc = compute_forecast(db, "bed_occupancy")
    assert fc["model"]["name"] == "naive-ma8"
    assert fc["model"]["insufficientHistory"] is True
    assert fc["mape"] is None  # 백테스트 불가는 미표기(정직)


def test_forecast_api_not_ready_then_cached(client, doctor_headers):
    from twin.db import SessionLocal
    from twin.forecast import run_forecast_cycle
    # 캐시 없음 → not_ready (200, graceful)
    r = client.get("/api/v1/kpi/forecast?metric=bed_occupancy", headers=doctor_headers)
    assert r.status_code == 200 and r.json()["data"] is None
    assert r.json()["meta"]["reason"] == "not_ready"
    # 워커 사이클 후 → 절단 조회
    _seed_ops_states(days=4)
    with SessionLocal() as db:
        assert run_forecast_cycle(db) == 3
    r = client.get("/api/v1/kpi/forecast?metric=bed_occupancy&horizon=6", headers=doctor_headers)
    body = r.json()
    assert r.status_code == 200
    assert len(body["data"]["points"]) == 24  # 6h × 4bin
    assert body["meta"]["scope"] == "operational"
    # 비PHI 단언: 페이로드에 환자 식별자 없음
    assert "patientRef" not in json.dumps(body)
    # horizon 검증
    assert client.get("/api/v1/kpi/forecast?metric=bed_occupancy&horizon=7",
                      headers=doctor_headers).status_code == 422
    assert client.get("/api/v1/kpi/forecast?metric=nope", headers=doctor_headers).status_code == 422


def test_forecast_saturation_alert(client):
    """점유율이 임계(0.9) 위로 상승 추세 → forecast_bed_saturation 알림."""
    from twin.alerts import compute_alerts
    from twin.db import SessionLocal
    from twin.forecast import run_forecast_cycle
    # 상승 추세(0.80→0.95)로 포화를 12h 내 결정적 발생(위상/시각 무관 — 기존 시각의존 플래키 제거)
    _seed_ops_states(days=4, base=0.80, amp=0.04, trend=0.15)
    with SessionLocal() as db:
        run_forecast_cycle(db)
        alerts = compute_alerts(db)
    sat = [a for a in alerts if a["type"] == "forecast_bed_saturation"]
    assert sat and sat[0]["severity"] == "medium"
    assert "환자" not in sat[0]["message"]  # 비PHI 집계 메시지


def test_forecast_metrics_gauges(client):
    from twin.db import SessionLocal
    from twin.forecast import run_forecast_cycle
    _seed_ops_states(days=4)
    with SessionLocal() as db:
        run_forecast_cycle(db)
    text = client.get("/metrics").text
    assert 'twin_forecast_value{metric="bed_occupancy",horizon="24h"}' in text
    assert 'twin_forecast_insufficient{metric="bed_occupancy"} 0' in text
    assert "twin_states_rows" in text


def test_prune_retention_and_downsample(client):
    """S2: 보존기한 초과 삭제 + 30일 초과분 시간당 1행 다운샘플."""
    from sqlalchemy import func, select

    from twin.db import SessionLocal
    from twin.models import Twin, TwinState
    from twin.worker import _scheduled_prune
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        db.add(Twin(twin_id="t1", twin_type="ops", model="ops.v1"))
        # 다운샘플 대상 (시간당 4행 → 1행) — 시간 경계 정렬(버킷 수 결정적)
        old = (now - timedelta(days=40)).replace(minute=0, second=0, microsecond=0)
        ancient = now - timedelta(days=800)     # 보존기한(730일) 초과 → 삭제
        for i in range(8):
            db.add(TwinState(twin_id="t1", ts=old + timedelta(minutes=15 * i), state={"v": i}))
        for i in range(3):
            db.add(TwinState(twin_id="t1", ts=ancient + timedelta(minutes=i), state={"v": i}))
        db.add(TwinState(twin_id="t1", ts=now, state={"v": "fresh"}))  # 최근분 보존
        db.commit()
    _scheduled_prune()
    with SessionLocal() as db:
        remain = db.execute(select(func.count(TwinState.id))).scalar()
        oldest = db.execute(select(func.min(TwinState.ts))).scalar()
    # 8행(2시간 구간) → 2행 + 최근 1행 = 3, ancient 0
    assert remain == 3
    assert oldest.replace(tzinfo=timezone.utc) > now - timedelta(days=731)


def test_holt_winters_numeric_sanity():
    """HW 수치 안정성 — 평탄 시리즈는 평탄 예측."""
    from twin.forecast import holt_winters_forecast
    y = np.full(96 * 3, 0.5)
    fc, resid = holt_winters_forecast(y)
    assert np.allclose(fc, 0.5, atol=0.01)
    assert float(np.abs(resid).max()) < 0.01
