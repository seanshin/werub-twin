"""RAG 개인별 격리 테스트 — 서버 filter 전달 + 호출측 재필터(안전망)."""
from twin.clients.ai import AIClient


def test_personal_scope_requires_user_header(client):
    """개인 스코프는 X-Twin-User 부재 시 401(공유 'org' 버킷 폴백 차단)."""
    h = {"X-API-Key": "test-key", "X-Twin-Role": "doctor"}   # X-Twin-User 없음
    r = client.post("/api/v1/knowledge/docs/ask", json={"question": "협심증"}, headers=h)
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "USER_REQUIRED"


def test_team_scope_allowed_without_user_header(client, monkeypatch):
    """팀 스코프는 ns(team:dept)가 경계라 uid 부재 허용."""
    monkeypatch.setattr(AIClient, "rag_search", lambda self, q, top_k=8, filter=None: {"results": []})
    h = {"X-API-Key": "test-key", "X-Twin-Role": "doctor", "X-Twin-Dept": "cardio"}
    r = client.post("/api/v1/knowledge/docs/ask?scope=team", json={"question": "협심증"}, headers=h)
    assert r.status_code == 200


def test_docs_ask_passes_server_filter_and_isolates(client, doctor_headers, monkeypatch):
    captured = {}

    def fake_search(self, q, top_k=8, filter=None):   # noqa: A002
        captured["filter"] = filter
        return {"results": [
            {"metadata": {"ns": "twin-kb", "owner": "dr.kim", "title": "mine"}, "text": "A", "score": 0.9},
            {"metadata": {"ns": "twin-kb", "owner": "other", "title": "theirs"}, "text": "B", "score": 0.8},
        ]}

    monkeypatch.setattr(AIClient, "rag_search", fake_search)
    r = client.post("/api/v1/knowledge/docs/ask", json={"question": "협심증"}, headers=doctor_headers)  # uid=dr.kim
    assert r.status_code == 200
    d = r.json()["data"]
    # 서버 filter에 owner/ns 전달(v2.87.0+ 서버측 격리)
    assert captured["filter"] == {"$and": [{"owner": "dr.kim"}, {"ns": "twin-kb"}]}
    # 호출측 재필터(안전망) — 타 의료진 문서 제외
    assert len(d["passages"]) == 1 and d["passages"][0]["title"] == "mine"
    assert d["owner"] == "dr.kim"


def test_rag_search_omits_filter_when_none(monkeypatch):
    sent = {}

    class R:
        status_code = 200          # _request 서킷 판정용(status < 500 → success)

        def raise_for_status(self):
            pass

        def json(self):
            return {"results": []}

    c = AIClient.__new__(AIClient)
    c._headers = lambda: {}
    # AIClient는 전 요청을 _client.request(method, url, **kw)(서킷 경유)로 보냄
    c._client = type("FakeC", (), {
        "request": lambda self, method, url, json=None, headers=None, **kw: (sent.update(body=json), R())[1]})()
    c.rag_search("q", top_k=5)
    assert "filter" not in sent["body"] and sent["body"]["top_k"] == 5
    c.rag_search("q", top_k=5, filter={"owner": "x"})
    assert sent["body"]["filter"] == {"owner": "x"}
