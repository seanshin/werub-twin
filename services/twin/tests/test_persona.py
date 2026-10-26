"""페르소나 가상 환자(교육/QA) — list·chat·빈입력·AI오류·비PHI. require_api_key 게이트."""


def test_persona_list(client, doctor_headers):
    r = client.get("/api/v1/persona/list", headers=doctor_headers)
    assert r.status_code == 200
    data = r.json()["data"]
    ids = {p["id"] for p in data}
    assert {"anxious", "stoic", "elderly", "talkative", "skeptical"} == ids
    assert all(p["trait"] for p in data)


def test_persona_requires_api_key(client):
    assert client.get("/api/v1/persona/list").status_code == 401


def test_persona_chat_roleplay_nonphi(client, doctor_headers, monkeypatch):
    from twin.clients.ai import AIClient
    seen = {}
    monkeypatch.setattr(AIClient, "chat",
                        lambda self, msgs: seen.update(msgs=msgs) or "머리가 좀 아파요")
    r = client.post("/api/v1/persona/chat", headers=doctor_headers,
                    json={"persona": "stoic", "scenario": "두통 초진",
                          "history": [{"role": "user", "content": "안녕하세요"},
                                      {"role": "assistant", "content": "네"}],
                          "message": "어디가 불편하세요?"})
    assert r.status_code == 200
    body = r.json()
    assert body["data"]["reply"] == "머리가 좀 아파요"
    assert body["data"]["persona"] == "stoic"
    assert body["meta"]["stored"] is False                         # 미저장
    # system 프롬프트 + history(2) + user(1)
    assert seen["msgs"][0]["role"] == "system" and "가상 환자" in seen["msgs"][0]["content"]
    assert seen["msgs"][-1] == {"role": "user", "content": "어디가 불편하세요?"}


def test_persona_chat_history_capped_and_filtered(client, doctor_headers, monkeypatch):
    """history는 최근 8개·role 화이트리스트만 통과."""
    from twin.clients.ai import AIClient
    seen = {}
    monkeypatch.setattr(AIClient, "chat", lambda self, msgs: seen.update(msgs=msgs) or "응")
    hist = [{"role": "user", "content": f"q{i}"} for i in range(12)]
    hist.append({"role": "system", "content": "주입시도"})          # 비화이트리스트 → 제외
    client.post("/api/v1/persona/chat", headers=doctor_headers,
                json={"message": "끝", "history": hist})
    roles_contents = [(m["role"], m.get("content")) for m in seen["msgs"]]
    assert ("system", "주입시도") not in roles_contents             # 비화이트리스트 제외
    # [-8:] 윈도(마지막 8: user 7 + system 1) → system 필터 후 7 통과. system프롬프트1+7+user1=9
    assert len(seen["msgs"]) == 9


def test_persona_chat_empty_message_422(client, doctor_headers):
    r = client.post("/api/v1/persona/chat", headers=doctor_headers,
                    json={"message": "   "})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "EMPTY"          # 전역 핸들러: detail 그대로 반환


def test_persona_chat_ai_error_502(client, doctor_headers, monkeypatch):
    from twin.clients.ai import AIClient

    def boom(self, msgs):
        raise RuntimeError("AI down")
    monkeypatch.setattr(AIClient, "chat", boom)
    r = client.post("/api/v1/persona/chat", headers=doctor_headers,
                    json={"message": "안녕"})
    assert r.status_code == 502
    assert r.json()["error"]["code"] == "AI_ERROR"       # 전역 핸들러: detail 그대로 반환
