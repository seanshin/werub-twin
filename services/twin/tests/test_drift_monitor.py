"""드리프트 모니터 (거버넌스 §5) — TwinState 파생위험 분포 드리프트 + 엔드포인트."""
from datetime import datetime, timedelta, timezone

import numpy as np

from twin.db import SessionLocal
from twin.drift_monitor import compute_drift
from twin.models import TwinState

RNG = np.random.default_rng(11)


def _seed(values_per_row: list[float], start: datetime) -> None:
    """patient TwinState 행 삽입(riskScore = 주어진 값들, 시간 오름차순)."""
    with SessionLocal() as db:
        for i, v in enumerate(values_per_row):
            db.add(TwinState(twin_id=f"patient-T{i % 5}", ts=start + timedelta(minutes=i),
                             state={"riskScore": float(v), "readmissionRisk": float(v) / 100}))
        db.commit()


def test_insufficient_data(client):
    """데이터 부족 → status=insufficient(축적 중)."""
    with SessionLocal() as db:
        rep = compute_drift(db)
    assert rep["status"] == "insufficient"


def test_stable_distribution_no_drift(client):
    """baseline·recent 동일 분포 → 드리프트 없음(stable)."""
    base = datetime(2026, 6, 1, tzinfo=timezone.utc)
    _seed(RNG.normal(0.4, 0.05, 60).tolist(), base)
    with SessionLocal() as db:
        rep = compute_drift(db)
    assert rep["status"] == "ok" and rep["drifted"] == []
    assert rep["features"]["riskScore"]["band"] == "stable"


def test_shifted_distribution_flags_drift(client):
    """recent 윈도우서 riskScore 대폭 상승 → 유의 드리프트 플래그."""
    base = datetime(2026, 6, 1, tzinfo=timezone.utc)
    vals = RNG.normal(0.3, 0.04, 40).tolist() + RNG.normal(0.7, 0.04, 40).tolist()  # 후반 상승
    _seed(vals, base)
    with SessionLocal() as db:
        rep = compute_drift(db)
    assert rep["status"] == "ok" and "riskScore" in rep["drifted"]


def test_drift_endpoint_admin_only(client, admin_headers, doctor_headers):
    r_doc = client.get("/api/v1/kpi/drift", headers=doctor_headers)
    assert r_doc.status_code == 403            # 관리자 전용
    r_adm = client.get("/api/v1/kpi/drift", headers=admin_headers)
    assert r_adm.status_code == 200
    assert "status" in r_adm.json()["data"]
