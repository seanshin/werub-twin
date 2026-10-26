"""X7 RAG 팀공유·근거 — 팀 격리(교차0)·업로더만 삭제(F4)·근거 결합·식별자 미전송·플래그(F5)."""


class _FakeAI:
    """rag_index/rag_search/rag_delete/medical_reference 모킹 — 메타데이터 필터 시뮬."""
    store: list = []

    def rag_index(self, doc_id, text, metadata=None):
        _FakeAI.store.append({"doc_id": doc_id, "text": text, "metadata": metadata or {}})

    def rag_search(self, query, top_k=8, filter=None):
        # 서버측 필터 시뮬: ns(+owner) 매칭
        def match(m):
            if not filter:
                return True
            if "ns" in filter:
                return m.get("ns") == filter["ns"]
            if "$and" in filter:
                return all(m.get(k) == v for cond in filter["$and"] for k, v in cond.items())
            return True
        return {"results": [{"text": d["text"], "metadata": d["metadata"], "score": 0.9}
                            for d in _FakeAI.store if match(d["metadata"])]}

    def rag_delete(self, doc_id):
        _FakeAI.store = [d for d in _FakeAI.store if d["doc_id"] != doc_id]

    def medical_reference(self, question):
        _FakeAI.last_question = question
        return {"answer": "근거 요약", "sources": [{"title": "ADA 2026", "url": "http://x", "text": "관리 권고"}],
                "disclaimer": "참고용"}


def _patch_ai(monkeypatch):
    _FakeAI.store = []
    import twin.routers.knowledge as kn
    import twin.evidence as ev
    monkeypatch.setattr(kn, "AIClient", _FakeAI)
    monkeypatch.setattr(ev, "AIClient", _FakeAI)


def test_team_ns_isolation(client, monkeypatch):
    _patch_ai(monkeypatch)
    hdrA = {"X-API-Key": "test-key", "X-Twin-User": "drA", "X-Twin-Dept": "cardio"}
    hdrB = {"X-API-Key": "test-key", "X-Twin-User": "drB", "X-Twin-Dept": "neuro"}
    # cardio 팀에 업로드
    client.post("/api/v1/knowledge/docs?scope=team", headers=hdrA,
                json={"title": "심장 프로토콜", "text": "cardio protocol"})
    # cardio 멤버 검색 → 반환
    rA = client.post("/api/v1/knowledge/docs/ask?scope=team", headers=hdrA, json={"question": "protocol"})
    assert rA.json()["meta"]["matched"] == 1
    # neuro 멤버 검색 → 교차 누출 0
    rB = client.post("/api/v1/knowledge/docs/ask?scope=team", headers=hdrB, json={"question": "protocol"})
    assert rB.json()["meta"]["matched"] == 0


def test_team_delete_uploader_only(client, monkeypatch):
    _patch_ai(monkeypatch)
    hdrA = {"X-API-Key": "test-key", "X-Twin-User": "drA", "X-Twin-Dept": "cardio"}
    hdrC = {"X-API-Key": "test-key", "X-Twin-User": "drC", "X-Twin-Dept": "cardio"}  # 같은 팀, 다른 사람
    doc = client.post("/api/v1/knowledge/docs?scope=team", headers=hdrA,
                      json={"title": "t", "text": "x"}).json()["data"]["docId"]
    # 팀원(≠업로더) 삭제 → 403 (F4)
    assert client.delete(f"/api/v1/knowledge/docs/{doc}", headers=hdrC).status_code == 403
    # 업로더 삭제 → OK
    assert client.delete(f"/api/v1/knowledge/docs/{doc}", headers=hdrA).status_code == 200


def test_personal_isolation_unchanged(client, monkeypatch):
    _patch_ai(monkeypatch)
    h1 = {"X-API-Key": "test-key", "X-Twin-User": "u1"}
    h2 = {"X-API-Key": "test-key", "X-Twin-User": "u2"}
    client.post("/api/v1/knowledge/docs", headers=h1, json={"title": "내문서", "text": "mine"})
    assert client.post("/api/v1/knowledge/docs/ask", headers=h2,
                       json={"question": "mine"}).json()["meta"]["matched"] == 0


def test_evidence_attached_no_patient_id(client, monkeypatch, doctor_headers):
    """근거 결합 + 환자 식별자 AI 미전송."""
    _patch_ai(monkeypatch)
    import twin.routers.patients as pt

    # overview를 가벼운 더미로 — 위험지표 키워드 트리거
    def _fake_overview(pid, db):
        return {"data": {"riskProjection": {"inputs": {"hba1c": 7.8, "ldl": 162}, "ascvdCategory": "high",
                                            "riskLevel": "high", "egfr": 55, "ascvd10yrPct": 20,
                                            "ckdStage": "G3a", "contributors": [("HbA1c", 30)], "riskIndex": 0.6},
                         "clinical": {"conditions": 2, "medications": 3, "allergies": 0},
                         "demographics": {"age": 66, "sex": "male"}, "bed": None}}
    monkeypatch.setattr(pt, "patient_overview", _fake_overview)
    r = client.get("/api/v1/patients/P-test/handoff?evidence=true", headers=doctor_headers)
    body = r.json()
    assert r.status_code == 200
    assert body["data"].get("evidence")  # 근거 결합됨
    assert body["data"]["evidence"][0]["title"] == "ADA 2026"
    # 환자 식별자 AI 미전송
    assert "P-test" not in getattr(_FakeAI, "last_question", "")


def test_evidence_flag_off_no_ai_call(client, monkeypatch, doctor_headers):
    _patch_ai(monkeypatch)
    import twin.routers.patients as pt
    monkeypatch.setattr(pt, "patient_overview", lambda pid, db: {"data": {
        "riskProjection": {"inputs": {}, "riskLevel": "low"}, "clinical": {"conditions": 0, "medications": 0, "allergies": 0},
        "demographics": {"age": 40, "sex": "female"}, "bed": None}})
    _FakeAI.last_question = "SENTINEL"
    # evidence 미지정(기본 false) → AI 미호출
    r = client.get("/api/v1/patients/P-x/handoff", headers=doctor_headers)
    assert r.status_code == 200 and "evidence" not in r.json()["data"]
    assert _FakeAI.last_question == "SENTINEL"  # medical_reference 미호출
