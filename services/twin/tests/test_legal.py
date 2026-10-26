"""거버넌스 규제 자문 — 의료법 RAG(/api/v1/audit/legal). 관리자 전용·비PHI·위임."""


def test_legal_requires_admin(client, doctor_headers):
    """의사(비관리자)는 규제 자문 접근 불가(감사/거버넌스는 관리자 전용)."""
    r = client.post("/api/v1/audit/legal", json={"question": "디지털 트윈 동의 요건은?"}, headers=doctor_headers)
    assert r.status_code == 403


def test_legal_short_query_400(client, admin_headers):
    r = client.post("/api/v1/audit/legal", json={"question": "?"}, headers=admin_headers)
    assert r.status_code == 400


def test_legal_ask_proxies(client, admin_headers, monkeypatch):
    """관리자 질의 → 의료법 RAG 응답(answer·citations·legal_basis) 매핑."""
    class _AI:
        def medical_law_ask(self, q):
            assert "동의" in q
            return {"answer": "비식별이라도 재식별 가능 시 동의 필요", "citations": ["개인정보보호법 제2조"],
                    "legal_basis": "개인정보보호법", "rag_used": True, "model": "law-rag", "disclaimer": "참고용"}
    monkeypatch.setattr("twin.clients.ai.AIClient", _AI)

    r = client.post("/api/v1/audit/legal", json={"question": "디지털 트윈 비식별 데이터 동의 요건은?"},
                    headers=admin_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    assert "동의" in d["answer"]
    assert d["citations"] == ["개인정보보호법 제2조"]
    assert d["legalBasis"] == "개인정보보호법" and d["ragUsed"] is True
