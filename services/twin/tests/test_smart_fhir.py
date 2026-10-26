"""HIS SMART Backend Services 읽기 채널(#9~12·PR445) — 파싱 헬퍼 + client_credentials 토큰(사전배선).

env(secret) 미설정 시 SMART read 비활성(None)·기존 서비스-Bearer FHIR 경로 무영향 검증.
"""
from datetime import datetime, timedelta, timezone

from twin.routers.patients import (_his_central_line, _his_childpugh, _his_consciousness,
                                    _his_recent_surgery, _obs_coded_value)

# E2E 실측(2026-07-13): 시스템 2분리 — childpugh(score/class)·hepatic(ascites/meld).
_CP_SYS = "urn:hospital-run:childpugh"
_HEP_SYS = "urn:hospital-run:hepatic"


def _obs(system, code, **value):
    return {"code": {"coding": [{"system": system, "code": code}]}, **value}


def test_his_childpugh_panel():
    """HIS 정본 레퍼런스(2026-07-13): childpugh(score valueInteger·class valueCodeableConcept)·
    hepatic(ascites vCC NONE/MILD/MODERATE/TENSE·meld valueInteger). 뇌증 미보유. score 부재→None."""
    bundle = [{**_obs(_CP_SYS, "child-pugh-score", valueInteger=9), "effectiveDateTime": "2026-06-02T06:16:17Z"},
              _obs(_CP_SYS, "child-pugh-class", valueCodeableConcept={"coding": [{"code": "B"}]}),
              _obs(_HEP_SYS, "ascites", valueCodeableConcept={"text": "MODERATE"}),
              _obs(_HEP_SYS, "meld-score", valueInteger=15)]
    cp = _his_childpugh(bundle)
    assert cp["score"] == 9 and cp["childClass"] == "B" and cp["ascites"] == "MODERATE" and cp["meld"] == 15
    assert cp["encephalopathy"] is None   # HIS 미보유(정본 확정)
    assert cp["asOf"] == "2026-06-02T06:16:17Z"   # 신선도(최신 effectiveDateTime)
    assert _his_childpugh([]) is None


def test_his_acvpu_enumeration():
    """정본 ACVPU 값(ALERT/CONFUSION/VOICE/PAIN/UNRESPONSIVE) — ALERT만 비착란."""
    def acvpu(v):
        return _his_consciousness([_obs("http://loinc.org", "80288-4",
                                        valueCodeableConcept={"text": v})])["confused"]
    assert acvpu("ALERT") is False
    for v in ("CONFUSION", "VOICE", "PAIN", "UNRESPONSIVE"):
        assert acvpu(v) is True


def test_his_consciousness_gcs_acvpu():
    """GCS<15 또는 ACVPU≠Alert → confused. Alert → not confused."""
    assert _his_consciousness([_obs("http://loinc.org", "9269-2", valueInteger=13)])["confused"] is True
    assert _his_consciousness([_obs("http://loinc.org", "9269-2", valueInteger=15)])["confused"] is False
    assert _his_consciousness([_obs("http://loinc.org", "80288-4",
                                    valueCodeableConcept={"text": "Confused"})])["confused"] is True
    assert _his_consciousness([_obs("http://loinc.org", "80288-4",
                                    valueCodeableConcept={"text": "Alert"})])["confused"] is False
    assert _his_consciousness([]) is None


def test_his_recent_surgery_duration():
    """최근(≤30일) 수술 감지 + 마취시간>45분 → majorByDuration. 오래된/없음 → None."""
    recent = (datetime.now(timezone.utc) - timedelta(days=5)).isoformat()
    end_major = (datetime.now(timezone.utc) - timedelta(days=5) + timedelta(minutes=70)).isoformat()
    end_minor = (datetime.now(timezone.utc) - timedelta(days=5) + timedelta(minutes=20)).isoformat()
    old = (datetime.now(timezone.utc) - timedelta(days=200)).isoformat()

    def proc(start, end=None):
        p = {"status": "completed", "performedPeriod": {"start": start}}
        if end:
            p["performedPeriod"]["end"] = end
        return p
    assert _his_recent_surgery([proc(recent, end_major)]) == {"recentSurgery": True, "majorByDuration": True}
    assert _his_recent_surgery([proc(recent, end_minor)]) == {"recentSurgery": True, "majorByDuration": False}
    assert _his_recent_surgery([proc(old)]) is None
    assert _his_recent_surgery([]) is None


def test_his_central_line():
    """HIS #447 중심정맥관 Observation(code=central-line·system urn:hospital-run:device)."""
    assert _his_central_line([_obs("urn:hospital-run:device", "central-line")]) is True
    assert _his_central_line([_obs("urn:hospital-run:device", "foley")]) is False
    assert _his_central_line([]) is False


def test_obs_coded_value_types():
    """valueInteger/String/CodeableConcept/Quantity 추출."""
    assert _obs_coded_value([_obs("s", "c", valueInteger=7)], "s", "c") == 7
    assert _obs_coded_value([_obs("s", "c", valueQuantity={"value": 3.5})], "s", "c") == 3.5
    assert _obs_coded_value([_obs("s", "c", valueString="x")], "s", "c") == "x"
    assert _obs_coded_value([_obs("s", "c", valueInteger=7)], "s", "other") is None


def test_obs_coded_value_picks_latest():
    """시계열 다중 노출 → effectiveDateTime 최신값 선택(첫 항목 아님)."""
    old = {**_obs("s", "c", valueInteger=5), "effectiveDateTime": "2026-07-01T00:00:00Z"}
    new = {**_obs("s", "c", valueInteger=9), "effectiveDateTime": "2026-07-10T00:00:00Z"}
    assert _obs_coded_value([new, old], "s", "c") == 9   # bundle 순서 무관
    assert _obs_coded_value([old, new], "s", "c") == 9


def test_smart_read_token_gated_and_cached(monkeypatch):
    """secret 미설정 → None(비활성·사전배선). 설정 시 client_credentials POST → 토큰 캐시."""
    from twin.clients import his as hismod
    from twin.clients.his import HISClient
    from twin.config import settings
    hismod._SMART_READ_CACHE["value"] = None
    hismod._SMART_READ_CACHE["exp"] = 0.0
    # 미설정 → None(HTTP 미발생)
    monkeypatch.setattr(settings, "his_smart_read_client_secret", "", raising=False)
    assert HISClient()._smart_read_token() is None
    # 설정 → 토큰
    monkeypatch.setattr(settings, "his_smart_read_client_secret", "sekret", raising=False)
    calls = {"n": 0}

    class _Resp:
        status_code = 201
        def json(self):
            return {"access_token": "SMART-TOK", "expires_in": 300}

    def _post(url, **kw):
        calls["n"] += 1
        assert kw["data"]["grant_type"] == "client_credentials"
        assert "system/Procedure.read" in kw["data"]["scope"]
        return _Resp()
    monkeypatch.setattr(hismod.httpx, "post", _post)
    assert HISClient()._smart_read_token() == "SMART-TOK"
    # 캐시 → 재요청 없음
    assert HISClient()._smart_read_token() == "SMART-TOK"
    assert calls["n"] == 1


def test_smart_fhir_search_none_when_unconfigured(monkeypatch):
    """secret 미설정 → smart_fhir_search None(무영향·기존 fhir_search 불변)."""
    from twin.clients.his import HISClient
    from twin.config import settings
    monkeypatch.setattr(settings, "his_smart_read_client_secret", "", raising=False)
    assert HISClient().smart_fhir_search("Procedure", subject="Patient/x") is None
