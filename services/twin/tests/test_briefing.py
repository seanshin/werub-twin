"""X5 운영 브리핑 — 집계·md/csv·역할 게이트·비PHI 단언."""
import json
from datetime import datetime, timezone


def _seed_ops(client):
    from twin.db import SessionLocal
    from twin.models import Twin, TwinState
    with SessionLocal() as db:
        db.add(Twin(twin_id="ops-summary", twin_type="ops", model="ops.v1",
                    current_state={"beds": {"total": 40, "occupied": 30, "occupancyRate": 0.75},
                                   "icu": {"total": 8, "occupied": 5}, "er": {"avgWait": 35, "current": 6},
                                   "or": {"rooms": 5, "active": 3}}))
        db.add(TwinState(twin_id="ops-summary", ts=datetime.now(timezone.utc),
                         state={"beds": {"occupancyRate": 0.72}}))
        db.commit()


def test_briefing_build_and_roles(client, admin_headers, doctor_headers):
    _seed_ops(client)
    # 의사·관리자 허용
    assert client.get("/api/v1/briefing", headers=doctor_headers).status_code == 200
    r = client.get("/api/v1/briefing?window=24h", headers=admin_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["occupancy"]["bedsTotal"] == 40
    assert "patients" in d and "forecast" in d
    # 간호 역할 차단
    nurse = {"X-API-Key": "test-key", "X-Twin-User": "n1", "X-Twin-Role": "nurse"}
    assert client.get("/api/v1/briefing", headers=nurse).status_code == 403


def test_briefing_export_md_csv(client, doctor_headers):
    _seed_ops(client)
    md = client.get("/api/v1/briefing/export?format=md", headers=doctor_headers)
    assert md.status_code == 200 and "# 운영 브리핑" in md.text
    csv = client.get("/api/v1/briefing/export?format=csv", headers=doctor_headers)
    assert csv.status_code == 200 and csv.text.startswith("section,key,value")
    assert client.get("/api/v1/briefing/export?format=xml", headers=doctor_headers).status_code == 422


def test_briefing_non_phi(client, doctor_headers):
    _seed_ops(client)
    # 환자 트윈 추가(식별자 보유)
    from twin.db import SessionLocal
    from twin.models import Twin
    with SessionLocal() as db:
        db.add(Twin(twin_id="patient-p1", twin_type="patient", model="p.v1",
                    current_state={"patientRef": "Patient/secret-id", "riskLevel": "high", "riskScore": 0.8}))
        db.commit()
    raw = json.dumps(client.get("/api/v1/briefing", headers=doctor_headers).json())
    assert "Patient/" not in raw and "secret-id" not in raw  # 집계만, 식별자 없음
    assert "patientRef" not in raw
