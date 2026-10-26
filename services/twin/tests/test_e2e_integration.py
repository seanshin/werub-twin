"""E2E 통합 테스트 (E9) — 핵심 흐름을 실제 앱(TestClient)으로 검증.

인증 게이트·신원(me)·생체 시뮬·감사 영속화/관리자 게이트/내보내기·메트릭·KPI.
sqlite + fakeredis(conftest) — 외부 의존 없이 CI에서 재현.
"""
from __future__ import annotations

import logging


def test_auth_required(client):
    # API 키 없으면 401
    assert client.get("/api/v1/me").status_code == 401
    # 잘못된 키도 401
    assert client.get("/api/v1/me", headers={"X-API-Key": "wrong"}).status_code == 401


def test_me_identity(client, doctor_headers):
    r = client.get("/api/v1/me", headers=doctor_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["uid"] == "dr.kim" and d["role"] == "doctor"


def test_organ_simulation_flow(client, doctor_headers):
    for model in ("cardiovascular", "cardiac_ap", "respiratory", "renal_pk"):
        r = client.post("/api/v1/simulations/organ",
                        json={"model": model, "params": {}, "whatif": {}}, headers=doctor_headers)
        assert r.status_code == 200, model
        assert r.json()["data"]["base"]["model"] == model
    # 미지원 모델 422
    assert client.post("/api/v1/simulations/organ", json={"model": "bogus", "params": {}},
                       headers=doctor_headers).status_code == 422


def test_audit_admin_gate(client, admin_headers, doctor_headers):
    # 비관리자는 감사 로그 접근 불가(403)
    assert client.get("/api/v1/audit/logs", headers=doctor_headers).status_code == 403
    # 관리자는 200
    assert client.get("/api/v1/audit/logs", headers=admin_headers).status_code == 200


def test_audit_persist_and_export_e2e(client, admin_headers):
    # PHI 접근 로그 → 핸들러 영속화(미들웨어 actor 없이 직접 로깅, unknown actor 적재)
    logging.getLogger("twin.audit").info("PHI_ACCESS resource=Patient/E2E-1 endpoint=clinical")
    r = client.get("/api/v1/audit/logs?resource=E2E-1", headers=admin_headers)
    assert r.status_code == 200
    rows = r.json()["data"]
    assert len(rows) == 1 and rows[0]["resource"] == "Patient/E2E-1"
    # ATNA 내보내기
    ex = client.get("/api/v1/audit/export?format=atna&resource=E2E-1", headers=admin_headers)
    assert ex.status_code == 200 and "AuditMessages" in ex.text and "Patient/E2E-1" in ex.text
    # CSV 내보내기
    csv = client.get("/api/v1/audit/export?format=csv&resource=E2E-1", headers=admin_headers)
    assert csv.status_code == 200 and "Patient/E2E-1" in csv.text


def test_metrics_exposed(client):
    # /metrics 는 비인증(스크레이프) — 감사 카운터·집계 노출
    r = client.get("/metrics")
    assert r.status_code == 200
    assert "twin_audit_persisted_total" in r.text
    assert "twin_beds_total" in r.text


def test_twins_list_empty(client, doctor_headers):
    r = client.get("/api/v1/twins?type=facility", headers=doctor_headers)
    assert r.status_code == 200 and isinstance(r.json()["data"], list)
