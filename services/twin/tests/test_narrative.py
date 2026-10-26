"""D단계 아바타 내러티브 — 비식별 요약·상태/주의/지도 구조화·대화 ask·AI 폴백."""
import json


class _HIS:
    def fhir_read(self, rt, pid):
        return {"id": pid, "gender": "male", "birthDate": "1958-03-15", "name": [{"text": "홍길동"}],
                "identifier": [{"value": "P2026-0001"}]}

    def fhir_search(self, rt, **k):
        if rt == "Condition":
            return {"entry": [{"resource": {"code": {"text": "제2형 당뇨병"}}}]}
        if rt == "MedicationRequest":
            return {"entry": [{"resource": {"medicationCodeableConcept": {"text": "metformin"}}}]}
        return {}

    def bundle_resources(self, b):
        return [e["resource"] for e in (b.get("entry") or [])]


def _ov():
    return {"data": {"riskProjection": {"ascvd10yrPct": 27.8, "ascvdCategory": "high", "egfr": 55, "ckdStage": "G3a"},
                     "demographics": {"name": "홍길동", "age": 68, "sex": "male"},
                     "alerts": [{"type": "patient_high_risk"}]}}


def _patch(monkeypatch):
    import twin.routers.patients as pt
    monkeypatch.setattr(pt, "patient_overview", lambda pid, db: _ov())
    monkeypatch.setattr(pt, "HISClient", _HIS)
    return pt


def test_narrative_structured_non_phi(client, doctor_headers, monkeypatch):
    """비식별 요약 → 상태/주의/지도 JSON 파싱 + name/mrn AI 미전송."""
    pt = _patch(monkeypatch)
    captured = {}

    class _AI:
        def chat(self, messages, model="qwen2.5:7b"):
            captured["messages"] = messages
            return '여기 결과: {"status":"고위험 당뇨·CKD","cautions":["eGFR 주의"],"guidance":["혈당 관리","신기능 추적"]}'
    monkeypatch.setattr(pt, "AIClient", _AI)

    body = client.get("/api/v1/patients/P-1/narrative", headers=doctor_headers).json()["data"]
    assert body["narrative"]["status"] == "고위험 당뇨·CKD"
    assert body["narrative"]["cautions"] == ["eGFR 주의"]
    assert len(body["narrative"]["guidance"]) == 2
    raw = json.dumps(captured["messages"], ensure_ascii=False)
    assert "홍길동" not in raw and "P2026-0001" not in raw  # 비식별
    assert "68세" in raw and "제2형 당뇨병" in raw and "metformin" in raw


def test_narrative_ai_fallback_keeps_summary(client, doctor_headers, monkeypatch):
    """AI 미가용 → error + 요약 유지(무영향)."""
    pt = _patch(monkeypatch)

    class _AI:
        def chat(self, messages, model="qwen2.5:7b"):
            raise RuntimeError("ai down")
    monkeypatch.setattr(pt, "AIClient", _AI)

    body = client.get("/api/v1/patients/P-1/narrative", headers=doctor_headers).json()["data"]
    assert body["error"].startswith("ai down")
    assert "68세" in body["summary"]


def test_narrative_ask(client, doctor_headers, monkeypatch):
    """대화 ask — 비식별 컨텍스트 + 질문 → 답변. 짧은 질문 400."""
    pt = _patch(monkeypatch)

    class _AI:
        def chat(self, messages, model="qwen2.5:7b"):
            return "가장 주의할 점은 신기능 저하(eGFR 55)입니다."
    monkeypatch.setattr(pt, "AIClient", _AI)

    r = client.post("/api/v1/patients/P-1/narrative/ask", json={"question": "지금 가장 주의할 점은?"},
                    headers=doctor_headers)
    assert r.status_code == 200 and "신기능" in r.json()["data"]["answer"]
    assert client.post("/api/v1/patients/P-1/narrative/ask", json={"question": "?"},
                       headers=doctor_headers).status_code == 400


def test_narrative_ask_blocks_phi_identifiers(client, doctor_headers, monkeypatch):
    """H2: 질문에 주민번호/MRN 추정 숫자열 → 400(AI 전송 차단)."""
    _patch(monkeypatch)

    class _AI:
        def chat(self, messages, model="qwen2.5:7b"):
            raise AssertionError("PHI 의심 질문은 AI로 전송되면 안 됨")
    monkeypatch.setattr(__import__("twin.routers.patients", fromlist=["x"]), "AIClient", _AI)
    for q in ["환자 901225-1234567 상태?", "MRN 12345678 어때?"]:
        r = client.post("/api/v1/patients/P-1/narrative/ask", json={"question": q}, headers=doctor_headers)
        assert r.status_code == 400 and r.json()["error"]["code"] == "PHI_SUSPECTED"


def test_parse_narrative_robust_against_malformed_json():
    """LLM이 중복/미완결 JSON을 반환해도 raw 덤프 금지 — status만 관대 추출 또는 None."""
    from twin.routers.patients import _parse_narrative
    # 중복/손상 JSON(화면 회귀): 첫 균형객체 파싱 실패 → status 정규식 폴백
    bad = ('{"status":"환자는 폐렴을 동반.","cautions":["eGFR 57.7 G3a 단계의 신 '
           '{ "status": "중복", "" ] }')
    r = _parse_narrative(bad)
    assert r is not None and r["status"] == "환자는 폐렴을 동반."
    assert "{" not in (r["status"] or "")          # raw JSON 덤프 아님
    # 코드펜스 정상 JSON → 완전 파싱
    good = '```json\n{"status":"안정","cautions":["c1"],"guidance":["g1"]}\n```'
    assert _parse_narrative(good) == {"status": "안정", "cautions": ["c1"], "guidance": ["g1"]}
    # JSON 부재 → None(프론트가 결정적 summary로 폴백)
    assert _parse_narrative("그냥 평문입니다") is None
    assert _parse_narrative("") is None
