"""X2 환자 위험 궤적 — 기울기·severity·미산출 사유·알림·워크리스트·히트맵 (비PHI 단언)."""
import json
from datetime import datetime, timedelta, timezone


def _pts(hours: float, values: list[float | None]):
    now = datetime.now(timezone.utc)
    step = hours / max(len(values) - 1, 1)
    return [(now - timedelta(hours=hours) + timedelta(hours=step * i), v)
            for i, v in enumerate(values)]


def test_trajectory_rising_high():
    from twin.risk.trajectory import compute_trajectory
    # 24h 동안 0.3 → 0.7 (기울기 0.4/일, 현재 ≥0.5) → high
    traj = compute_trajectory(_pts(24, [0.3 + 0.04 * i for i in range(11)]))
    assert traj["deteriorating"] is True and traj["severity"] == "high"
    assert traj["slopePerDay"] > 0.3


def test_trajectory_falling_and_flat():
    from twin.risk.trajectory import compute_trajectory
    falling = compute_trajectory(_pts(24, [0.7 - 0.03 * i for i in range(11)]))
    assert falling["deteriorating"] is False and falling["severity"] is None
    flat = compute_trajectory(_pts(24, [0.4] * 11))
    assert flat["deteriorating"] is False and abs(flat["slopePerDay"]) < 0.01


def test_trajectory_insufficient_and_not_applicable():
    from twin.risk.trajectory import compute_trajectory
    assert compute_trajectory(_pts(24, [0.4, 0.5, 0.6])) is None          # 포인트 부족
    assert compute_trajectory(_pts(24, [None] * 12)) is None              # 적응 미적용(소아: riskScore null)


def _seed_patient(twin_id: str, scores: list[float | None], bed: str | None = None):
    from twin.db import SessionLocal
    from twin.models import Twin, TwinState
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        st = {"patientRef": f"Patient/{twin_id[8:]}", "bedRef": bed,
              "riskScore": scores[-1], "riskLevel": "medium"}
        db.add(Twin(twin_id=twin_id, twin_type="patient", model="patient.v1", current_state=st))
        for i, v in enumerate(scores):
            ts = now - timedelta(hours=20) + timedelta(hours=2 * i)
            db.add(TwinState(twin_id=twin_id, ts=ts,
                             state={"riskScore": v, "bedRef": bed, "riskLevel": "medium"}))
        db.commit()


def test_deteriorating_alert_and_worklist_order(client, doctor_headers):
    from twin.alerts import compute_alerts
    from twin.db import SessionLocal
    # A: 절대값 높지만 안정 / B: 낮지만 급악화 → 알림은 B만(deteriorating)
    _seed_patient("patient-stableA", [0.55] * 11)
    _seed_patient("patient-worseB", [0.2 + 0.035 * i for i in range(11)])
    with SessionLocal() as db:
        alerts = compute_alerts(db)
    det = [a for a in alerts if a["type"] == "patient_risk_deteriorating"]
    assert len(det) == 1 and det[0]["target"] == "patient-worseB"
    # 워크리스트: 악화 가중으로 B(0.55 < A이지만 slope 가중)가 상위 경쟁
    r = client.get("/api/v1/patients/worklist", headers=doctor_headers)
    items = r.json()["data"]
    b = next(i for i in items if i["twinId"] == "patient-worseB")
    assert b["deteriorating"] is True and b["slopePerDay"] > 0.3


def test_trend_includes_trajectory_and_reason(client, doctor_headers):
    _seed_patient("patient-p1", [0.3 + 0.04 * i for i in range(11)])
    r = client.get("/api/v1/patients/p1/trend", headers=doctor_headers)
    body = r.json()
    assert body["data"]["trajectory"]["deteriorating"] is True
    # 포인트 부족 환자 → trajectory null + 사유
    _seed_patient("patient-p2", [0.4, 0.5])
    r2 = client.get("/api/v1/patients/p2/trend", headers=doctor_headers)
    assert r2.json()["data"]["trajectory"] is None
    assert r2.json()["meta"]["trajectoryReason"] == "not_applicable_or_insufficient"


def test_risk_heatmap_non_phi(client, doctor_headers):
    from twin.db import SessionLocal
    from twin.models import Twin
    with SessionLocal() as db:
        db.add(Twin(twin_id="bed-1", twin_type="facility", model="bed.v1",
                    current_state={"ward": "W3", "status": "OCCUPIED"}))
        db.commit()
    _seed_patient("patient-h1", [0.4 + 0.02 * i for i in range(11)], bed="bed-1")
    r = client.get("/api/v1/kpi/patients?metric=risk_heatmap", headers=doctor_headers)
    body = r.json()
    assert r.status_code == 200
    wards = {w["ward"] for w in body["data"]["wards"]}
    assert "W3" in wards
    raw = json.dumps(body)
    assert "patientRef" not in raw and "Patient/" not in raw  # 비PHI: 환자 식별자 부재
