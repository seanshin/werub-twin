"""P1b 위험카드 번들 + 요청스코프 HIS 메모(perf-ux-enhancement.plan §P1b) — 중복 제거·격리·계측 정합."""
from twin import telemetry
from twin.clients.his import HISClient, request_memo


class _Resp:
    status_code = 200

    def json(self):
        return {"resourceType": "Bundle", "entry": []}

    def raise_for_status(self):
        return None


class _StubHttp:
    def __init__(self):
        self.calls = 0

    def get(self, path, params=None, headers=None):
        self.calls += 1
        return _Resp()


def _client(monkeypatch) -> tuple[HISClient, _StubHttp]:
    monkeypatch.setattr(HISClient, "_headers", lambda self: {})
    c = HISClient()
    stub = _StubHttp()
    c._client = stub
    return c, stub


def test_request_memo_dedupes_and_skips_his_counter(monkeypatch):
    """메모 안: 동일 호출 1회만 실전송·계측도 1회. 상이 호출은 각각 전송."""
    c, stub = _client(monkeypatch)
    telemetry.reset()
    tok = telemetry.begin_request()
    with request_memo():
        c.fhir_search("Condition", subject="Patient/P1", _count=20)
        c.fhir_search("Condition", subject="Patient/P1", _count=20)   # 히트
        c.fhir_search("Observation", subject="Patient/P1", _count=100)
    assert stub.calls == 2
    assert telemetry.end_request(tok, route="/x", method="GET", dur_ms=1.0) == 2  # 히트는 미집계


def test_without_memo_no_dedup(monkeypatch):
    """메모 밖(기존 경로): 동일 호출도 매번 전송 — 기존 동작 무회귀."""
    c, stub = _client(monkeypatch)
    c.fhir_search("Condition", subject="Patient/P1")
    c.fhir_search("Condition", subject="Patient/P1")
    assert stub.calls == 2


def test_memo_scope_ends_with_block(monkeypatch):
    """with 종료 후 메모 소멸(요청 수명 — PHI 저장 아님)."""
    c, stub = _client(monkeypatch)
    with request_memo():
        c.fhir_search("Condition", subject="Patient/P1")
    c.fhir_search("Condition", subject="Patient/P1")
    assert stub.calls == 2


def test_risk_cards_bundle_all_sections(client, doctor_headers, monkeypatch):
    """번들: 카드 10종 섹션 일괄 반환 — 개별 카드와 동일 계산(sPESI 등 스팟 확인)."""
    from twin.clients.his import HISClient as H
    monkeypatch.setattr(H, "fhir_read", lambda self, rt, pid: {
        "resourceType": "Patient", "id": "P1", "gender": "male", "birthDate": "1945-01-01"})
    conds = [{"resourceType": "Condition", "code": {"text": "Gastric cancer"}}]
    monkeypatch.setattr(H, "fhir_search", lambda self, rt, **kw: {"_rtype": rt})
    monkeypatch.setattr(H, "bundle_resources",
                        lambda self, b: {"Condition": conds}.get(b.get("_rtype"), []))
    monkeypatch.setattr(H, "twin_vitals", lambda self, pid: {"status": "error"})
    r = client.get("/api/v1/patients/P1/risk-cards", headers=doctor_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    assert set(d) == {"afib", "inpatient", "caprini", "pneumonia", "pe", "peSeverity", "dvt", "liver",
                      "giBleed", "pancreatitis"}
    assert d["peSeverity"]["spesi"]["components"]["cancer"] == 1     # 81세·암 → age80+cancer
    assert d["peSeverity"]["spesi"]["components"]["age80"] == 1
    assert r.json()["meta"]["errors"] is None and r.json()["meta"]["stored"] is False


def test_risk_cards_bundle_per_card_isolation(client, doctor_headers, monkeypatch):
    """카드 1종 실패 → 해당 섹션 null+errors 격리, 나머지는 정상(부분 degrade)."""
    from twin.clients.his import HISClient as H
    from twin.routers import patients as pmod
    monkeypatch.setattr(H, "fhir_read", lambda self, rt, pid: {
        "resourceType": "Patient", "id": "P1", "gender": "female", "birthDate": "1990-01-01"})
    monkeypatch.setattr(H, "fhir_search", lambda self, rt, **kw: {"_rtype": rt})
    monkeypatch.setattr(H, "bundle_resources", lambda self, b: [])
    monkeypatch.setattr(H, "twin_vitals", lambda self, pid: {"status": "error"})

    def boom(pid, **kw):
        raise RuntimeError("card down")
    monkeypatch.setattr(pmod, "liver_risk", boom)
    r = client.get("/api/v1/patients/P1/risk-cards", headers=doctor_headers)
    assert r.status_code == 200
    j = r.json()
    assert j["data"]["liver"] is None and j["meta"]["errors"] == {"liver": "RuntimeError"}
    assert j["data"]["pneumonia"] is not None
