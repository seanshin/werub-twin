"""감사 대시보드 라우터 테스트 (E7) — /api/v1/audit 조회·통계·이상·내보내기·법령자문.

관리자 게이트(X-Twin-Role=admin)·필터·페이지네이션·CSV/ATNA 내보내기를 실 엔드포인트로 검증.
AuditLog 행을 sqlite에 직접 시드(client 픽스처가 테이블 생성).
"""
from datetime import datetime, timedelta, timezone

import pytest


def _seed(rows):
    """AuditLog 행을 테스트 DB에 직접 적재."""
    from twin.db import SessionLocal
    from twin.models import AuditLog
    db = SessionLocal()
    try:
        for r in rows:
            db.add(AuditLog(**r))
        db.commit()
    finally:
        db.close()


@pytest.fixture
def seeded(client):
    """관리자 게이트 통과용 client + 표본 감사 로그 3건."""
    base = datetime(2026, 6, 20, 12, 0, 0, tzinfo=timezone.utc)
    _seed([
        {"ts": base, "actor_uid": "dr.kim", "actor_role": "doctor",
         "action": "PHI_ACCESS", "resource": "Patient/P-1", "endpoint": "clinical",
         "source_ip": "10.0.0.1"},
        {"ts": base + timedelta(minutes=5), "actor_uid": "dr.kim", "actor_role": "doctor",
         "action": "PHI_ACCESS", "resource": "Patient/P-2", "endpoint": "imaging",
         "source_ip": "10.0.0.1"},
        {"ts": base + timedelta(minutes=10), "actor_uid": "admin", "actor_role": "admin",
         "action": "PHI_WRITE", "resource": "RiskAssessment/Patient/P-1",
         "endpoint": "writeback-risk", "source_ip": "10.0.0.2"},
    ])
    return client


# ── 관리자 게이트 ──
def test_logs_requires_admin(client, doctor_headers):
    r = client.get("/api/v1/audit/logs", headers=doctor_headers)
    assert r.status_code == 403 and r.json()["error"]["code"] == "FORBIDDEN"


def test_logs_no_role_forbidden(client):
    r = client.get("/api/v1/audit/logs", headers={"X-API-Key": "test-key"})
    assert r.status_code == 403


# ── /logs 조회·필터·페이지네이션 ──
def test_logs_list_desc_and_meta(seeded, admin_headers):
    r = seeded.get("/api/v1/audit/logs", headers=admin_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["meta"]["total"] == 3
    # ts 내림차순 — 최신(writeback-risk)이 선두
    assert body["data"][0]["endpoint"] == "writeback-risk"
    assert body["data"][0]["actor_uid"] == "admin"


def test_logs_filter_by_actor(seeded, admin_headers):
    r = seeded.get("/api/v1/audit/logs?actor=dr.kim", headers=admin_headers)
    assert r.status_code == 200
    data = r.json()["data"]
    assert len(data) == 2 and all(x["actor_uid"] == "dr.kim" for x in data)


def test_logs_filter_resource_ilike_and_endpoint_action(seeded, admin_headers):
    # resource 부분일치(ilike)
    r = seeded.get("/api/v1/audit/logs?resource=P-1", headers=admin_headers)
    assert {x["resource"] for x in r.json()["data"]} == {"Patient/P-1", "RiskAssessment/Patient/P-1"}
    # endpoint 정확일치 + action
    r = seeded.get("/api/v1/audit/logs?endpoint=imaging&action=PHI_ACCESS", headers=admin_headers)
    data = r.json()["data"]
    assert len(data) == 1 and data[0]["endpoint"] == "imaging"


def test_logs_time_window_filter(seeded, admin_headers):
    # 12:07 이후 → writeback-risk(12:10)만
    r = seeded.get("/api/v1/audit/logs?since=2026-06-20T12:07:00Z", headers=admin_headers)
    data = r.json()["data"]
    assert len(data) == 1 and data[0]["endpoint"] == "writeback-risk"
    # until 경계
    r = seeded.get("/api/v1/audit/logs?until=2026-06-20T12:00:30Z", headers=admin_headers)
    assert len(r.json()["data"]) == 1


def test_logs_pagination(seeded, admin_headers):
    r = seeded.get("/api/v1/audit/logs?limit=1&offset=1", headers=admin_headers)
    body = r.json()
    assert len(body["data"]) == 1 and body["meta"]["total"] == 3
    assert body["meta"]["limit"] == 1 and body["meta"]["offset"] == 1


def test_logs_bad_datetime_422(seeded, admin_headers):
    r = seeded.get("/api/v1/audit/logs?since=not-a-date", headers=admin_headers)
    assert r.status_code == 422 and r.json()["error"]["code"] == "BAD_DATETIME"


# ── /stats 집계 ──
def test_stats_aggregates(seeded, admin_headers):
    r = seeded.get("/api/v1/audit/stats", headers=admin_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["total"] == 3
    by_actor = {x["key"]: x["count"] for x in d["by_actor"]}
    assert by_actor["dr.kim"] == 2 and by_actor["admin"] == 1
    by_ep = {x["key"]: x["count"] for x in d["by_endpoint"]}
    assert by_ep["clinical"] == 1 and by_ep["writeback-risk"] == 1
    assert {x["key"] for x in d["by_role"]} == {"doctor", "admin"}


def test_stats_empty(client, admin_headers):
    r = client.get("/api/v1/audit/stats", headers=admin_headers)
    assert r.status_code == 200 and r.json()["data"]["total"] == 0


# ── /anomalies ──
def test_anomalies_shape(seeded, admin_headers):
    r = seeded.get("/api/v1/audit/anomalies", headers=admin_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["meta"]["count"] == len(body["data"])
    assert "actor" in body["meta"]["note"]


# ── /export CSV·ATNA ──
def test_export_csv(seeded, admin_headers):
    r = seeded.get("/api/v1/audit/export", headers=admin_headers)
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    assert "twin-audit.csv" in r.headers["content-disposition"]
    body = r.text
    assert body.splitlines()[0] == "id,ts,actor_uid,actor_role,action,resource,endpoint,source_ip"
    assert "dr.kim" in body and "writeback-risk" in body


def test_export_atna(seeded, admin_headers):
    r = seeded.get("/api/v1/audit/export?format=atna", headers=admin_headers)
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/xml")
    assert "twin-audit.atna.xml" in r.headers["content-disposition"]
    assert "<AuditMessages>" in r.text


def test_export_bad_format_422(seeded, admin_headers):
    r = seeded.get("/api/v1/audit/export?format=pdf", headers=admin_headers)
    assert r.status_code == 422   # pattern ^(csv|atna)$


# ── /legal 규제자문(AI 위임) ──
def test_legal_short_question_400(client, admin_headers):
    r = client.post("/api/v1/audit/legal", json={"question": "응?"}, headers=admin_headers)
    assert r.status_code == 400 and r.json()["error"]["code"] == "BAD_QUERY"


def test_legal_requires_admin(client, doctor_headers):
    r = client.post("/api/v1/audit/legal", json={"question": "동의 보관 기간은?"}, headers=doctor_headers)
    assert r.status_code == 403


def test_legal_ok(client, admin_headers, monkeypatch):
    from twin.clients.ai import AIClient
    monkeypatch.setattr(AIClient, "medical_law_ask", lambda self, q: {
        "answer": "전자의무기록 보존 10년", "citations": ["의료법 §22"],
        "legal_basis": "의료법", "rag_used": True, "model": "law-rag"})
    r = client.post("/api/v1/audit/legal", json={"question": "의무기록 보존 기간은?"}, headers=admin_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["answer"].startswith("전자의무기록") and d["ragUsed"] is True
    assert d["citations"] == ["의료법 §22"]
    assert r.json()["meta"]["stored"] is False


def test_legal_ai_error_wrapped(client, admin_headers, monkeypatch):
    from twin.clients.ai import AIClient
    def _boom(self, q):
        raise RuntimeError("upstream down")
    monkeypatch.setattr(AIClient, "medical_law_ask", _boom)
    r = client.post("/api/v1/audit/legal", json={"question": "개인정보 처리 적법성?"}, headers=admin_headers)
    assert r.status_code >= 500
    assert r.json()["error"]["code"] == "AI_LAW_ERROR"
