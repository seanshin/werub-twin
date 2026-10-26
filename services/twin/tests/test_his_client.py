"""HISClient 단위 — get 언랩·동의게이트(403)·FHIR·bundle 헬퍼(FakeClient 주입). 커버리지 하드닝."""
import pytest

import twin.clients.his as H
from twin.circuit import breaker
from twin.clients.his import HISClient


class _Resp:
    def __init__(self, payload=None, status=200):
        self._p, self.status_code = payload, status
        self.headers = {}

    def raise_for_status(self):
        if self.status_code >= 400:
            import httpx
            raise httpx.HTTPStatusError("err", request=None, response=None)

    def json(self):
        return self._p


class _Fake:
    def __init__(self, resp):
        self.resp, self.calls = resp, []

    def get(self, path, params=None, headers=None, timeout=None):
        self.calls.append(("GET", path, params))
        return self.resp

    def post(self, path, json=None, headers=None):
        self.calls.append(("POST", path, json))
        return self.resp


@pytest.fixture(autouse=True)
def _static_token(monkeypatch):
    monkeypatch.setattr(H.settings, "his_api_token", "tok")   # 로그인 우회
    breaker("his").record_success()                            # 서킷 닫힘 보장


def _client(resp):
    c = HISClient()
    c._client = _Fake(resp)
    return c


# ── 정적 bundle 헬퍼 ──
def test_bundle_helpers():
    b = {"total": 2, "entry": [{"resource": {"id": "a"}}, {"resource": {"id": "b"}}, "bad"]}
    assert HISClient.bundle_total(b) == 2
    assert [r["id"] for r in HISClient.bundle_resources(b)] == ["a", "b"]
    assert HISClient.bundle_total("x") == 0 and HISClient.bundle_resources(None) == []


# ── get() data 언랩 ──
def test_get_unwraps_data_envelope():
    assert _client(_Resp({"data": [1, 2]})).get("/x") == [1, 2]
    assert _client(_Resp({"x": 1})).get("/x") == {"x": 1}         # data 없으면 원본
    assert _client(_Resp([9])).get("/x") == [9]                   # 리스트 그대로


def test_list_beds_path():
    c = _client(_Resp({"data": []}))
    c.list_beds()
    assert c._client.calls[-1][1] == "/api/v1/beds/list"


# ── 동의 게이트(403) ──
def test_twin_vitals_consent_required():
    assert _client(_Resp(status=403)).twin_vitals("p1") == {"status": "consent_required"}


def test_twin_vitals_ok():
    out = _client(_Resp({"data": {"vitalSigns": [{"heartRate": 80}]}})).twin_vitals("p1")
    assert out["status"] == "ok" and out["data"]["vitalSigns"][0]["heartRate"] == 80


def test_twin_imaging_consent_and_ok():
    assert _client(_Resp(status=403)).twin_imaging("p1")["status"] == "consent_required"
    out = _client(_Resp({"data": [{"studyUid": "1.2.3"}]})).twin_imaging("p1")
    assert out["status"] == "ok" and out["studies"][0]["studyUid"] == "1.2.3"


def test_twin_consent_dict():
    assert _client(_Resp({"data": {"consented": True}})).twin_consent("p1") == {"consented": True}


# ── FHIR ──
def test_fhir_read_and_search():
    assert _client(_Resp({"resourceType": "Patient", "id": "x"})).fhir_read("Patient", "x")["id"] == "x"
    c = _client(_Resp({"resourceType": "Bundle", "entry": []}))
    c.fhir_search("Observation", subject="Patient/x")
    assert "/fhir/R4/Observation" in c._client.calls[-1][1]


def test_ping():
    assert _client(_Resp(status=200)).ping() is True
    assert _client(_Resp(status=503)).ping() is False


# ── FHIR 레거시 403 → SMART 채널 폴백(2026-09-03 HIS 정본 강제 대응·3상태) ──
@pytest.fixture
def _reset_smart_first():
    H._FHIR_SMART_FIRST["active"] = False
    H._SMART_DENIED_RES.clear()
    yield
    H._FHIR_SMART_FIRST["active"] = False
    H._SMART_DENIED_RES.clear()


def test_fhir_403_falls_back_to_smart(monkeypatch, _reset_smart_first):
    """레거시 Bearer /fhir/R4/*가 403이면 SMART 채널로 재시도하고, 성공 시 SMART 우선으로 고정."""
    c = _client(_Resp({"resourceType": "OperationOutcome"}, status=403))
    smart_calls = []
    monkeypatch.setattr(HISClient, "_smart_fhir_get",
                        lambda self, seg, params: smart_calls.append((seg, params)) or
                        ("ok", {"resourceType": "Patient", "id": "x"}))
    out = c.fhir_read("Patient", "x")
    assert out["id"] == "x" and smart_calls == [("Patient/x", None)]
    assert H._FHIR_SMART_FIRST["active"] is True
    # SMART 우선 상태에서는 레거시를 건너뛴다(레거시 호출 수 불변)
    n_legacy = len(c._client.calls)
    assert c.fhir_search("Observation", subject="Patient/x")["id"] == "x"
    assert len(c._client.calls) == n_legacy


def test_fhir_403_without_smart_surfaces_error(monkeypatch, _reset_smart_first):
    """SMART 채널 불능이면 기존대로 레거시 오류를 표면화(fail-safe·무언 성공 금지)."""
    import httpx
    monkeypatch.setattr(HISClient, "_smart_fhir_get", lambda self, seg, params: ("unavailable", None))
    with pytest.raises(httpx.HTTPStatusError):
        _client(_Resp(status=403)).fhir_read("Patient", "x")
    assert H._FHIR_SMART_FIRST["active"] is False


def test_fhir_smart_first_recovers_to_legacy(monkeypatch, _reset_smart_first):
    """SMART 우선 상태에서 채널 불능이면 플래그 해제 후 레거시로 복귀(양방향 생존)."""
    H._FHIR_SMART_FIRST["active"] = True
    monkeypatch.setattr(HISClient, "_smart_fhir_get", lambda self, seg, params: ("unavailable", None))
    c = _client(_Resp({"resourceType": "Patient", "id": "y"}, status=200))
    assert c.fhir_read("Patient", "y")["id"] == "y"
    assert H._FHIR_SMART_FIRST["active"] is False


def test_fhir_denied_resource_keeps_smart_first(monkeypatch, _reset_smart_first):
    """허용목록 밖 리소스(denied)는 SMART 우선 플래그를 해제하지 않는다(스래싱 방지) —
    거부 리소스는 레거시로 진행해 원 오류를 표면화하고, 다른 리소스는 계속 SMART 우선."""
    import httpx
    H._FHIR_SMART_FIRST["active"] = True
    monkeypatch.setattr(HISClient, "_smart_fhir_get", lambda self, seg, params: ("denied", 403))
    with pytest.raises(httpx.HTTPStatusError):
        _client(_Resp(status=403)).fhir_search("MedicationRequest", subject="Patient/x")
    assert H._FHIR_SMART_FIRST["active"] is True   # denied가 플래그를 깨지 않음


def test_smart_denied_res_ttl_skips_retry(monkeypatch, _reset_smart_first):
    """거부 확인된 리소스는 TTL 동안 SMART 재시도 자체를 생략(denied 즉시 반환·이중 왕복 방지)."""
    import time as _t
    H._SMART_DENIED_RES["MedicationRequest"] = _t.monotonic() + 300
    c = HISClient()
    state, _ = c._smart_fhir_get("MedicationRequest", {"subject": "Patient/x"})
    assert state == "denied"
