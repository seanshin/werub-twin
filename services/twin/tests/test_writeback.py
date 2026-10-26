"""FHIR write-back 테스트 (A4-3) — RiskAssessment·DocumentReference 빌더(AI-flag) + 엔드포인트."""
import base64

from twin.writeback import build_document_reference, build_risk_assessment


def test_build_risk_assessment_aiflag_and_structure():
    base = {"ascvd10yrPct": 12.3, "ukpdsChd10yrPct": 8.0, "egfr": 75, "ckdStage": "G2",
            "riskIndex": 0.4, "riskLevel": "medium", "disclaimer": "참고용 자동산출"}
    ra = build_risk_assessment("P-1", base, "2026-06-10T00:00:00+00:00")
    assert ra["resourceType"] == "RiskAssessment" and ra["status"] == "final"
    # AI-flag 필수(HIS 정책: 미충족 400)
    assert ra["meta"]["tag"][0]["code"] == "machine-generated"
    assert ra["extension"][0]["url"].endswith("twin-ai-generated")
    assert ra["extension"][0]["valueBoolean"] is True
    assert ra["subject"]["reference"] == "Patient/P-1"
    codes = [c["code"] for c in ra["method"]["coding"]]
    assert {"ASCVD-PCE", "UKPDS56", "CKD-EPI-2021"} <= set(codes)
    assert len(ra["prediction"]) == 2                      # ASCVD + UKPDS
    assert ra["prediction"][0]["probabilityDecimal"] == 0.123   # 12.3% → 0.123


def test_build_risk_assessment_partial():
    # ASCVD만 있는 경우 → method/prediction 1개, eGFR/UKPDS 없음
    ra = build_risk_assessment("P-2", {"ascvd10yrPct": 5.0, "disclaimer": "x"}, "2026-06-10T00:00:00Z")
    assert [c["code"] for c in ra["method"]["coding"]] == ["ASCVD-PCE"]
    assert len(ra["prediction"]) == 1


def test_build_risk_assessment_includes_kcvd_and_prevent():
    """검증 모델(K-CVD·PREVENT)이 EHR write-back에 포함되어야(과거 누락 회귀 가드)."""
    base = {"kcvdAscvd10yrPct": 3.1, "preventAscvd10yrPct": 6.2, "ascvd10yrPct": 11.0,
            "disclaimer": "x"}
    ra = build_risk_assessment("P-3", base, "2026-06-21T00:00:00Z")
    codes = [c["code"] for c in ra["method"]["coding"]]
    assert {"K-CVD", "PREVENT", "ASCVD-PCE"} <= set(codes)
    probs = {p["outcome"]["text"]: p["probabilityDecimal"] for p in ra["prediction"]}
    assert any("K-CVD" in t for t in probs) and any("PREVENT" in t for t in probs)
    # K-CVD 3.1% → 0.031
    assert ra["prediction"][0]["probabilityDecimal"] == 0.031


def test_build_document_reference_sbar():
    sbar = {"S": "66세 남", "B": "진단 2", "A": "ASCVD 12%", "R": "혈당 관리"}
    dr = build_document_reference("P-1", sbar, "2026-06-10T00:00:00+00:00")
    assert dr["resourceType"] == "DocumentReference" and dr["status"] == "current"
    assert dr["meta"]["tag"][0]["code"] == "machine-generated"      # AI-flag
    assert dr["extension"][0]["valueBoolean"] is True
    assert dr["subject"]["reference"] == "Patient/P-1"
    assert dr["type"]["coding"][0]["code"] == "SBAR"
    decoded = base64.b64decode(dr["content"][0]["attachment"]["data"]).decode()
    assert "S(상황): 66세 남" in decoded and "R(권고): 혈당 관리" in decoded


def test_user_token_idor_and_missing(monkeypatch):
    import json
    import time

    import fakeredis
    import pytest

    from twin import db as dbmod
    from twin.writeback import SmartSessionRequired, user_token
    fake = fakeredis.FakeRedis(decode_responses=True)
    monkeypatch.setattr(dbmod, "_redis_client", fake)
    with pytest.raises(SmartSessionRequired):     # 토큰 없음
        user_token("dr.kim", "P-1")
    with pytest.raises(SmartSessionRequired):     # uid 없음
        user_token(None, "P-1")
    fake.set("smart:tok:dr.kim", json.dumps({"access_token": "T", "patient": "P-OTHER", "exp": time.time() + 600}))
    with pytest.raises(SmartSessionRequired):     # 토큰-환자 불일치(IDOR 차단)
        user_token("dr.kim", "P-1")
    fake.set("smart:tok:dr.kim", json.dumps({"access_token": "T", "patient": "P-1", "exp": time.time() + 600}))
    assert user_token("dr.kim", "P-1") == "T"     # 일치 → 토큰 반환
    fake.set("smart:tok:dr.kim", json.dumps({"access_token": "T", "patient": "P-1", "exp": time.time() - 1}))
    with pytest.raises(SmartSessionRequired):     # 만료
        user_token("dr.kim", "P-1")


def test_writeback_sbar_endpoint(client, doctor_headers, monkeypatch):
    from twin.routers import patients as P
    import twin.writeback as wb
    monkeypatch.setattr(P, "patient_handoff",
                        lambda pid, db: {"data": {"sbar": {"S": "x", "B": "y", "A": "z", "R": "w"}}})
    monkeypatch.setattr(wb, "user_token", lambda uid, pid: "USERTOK")
    monkeypatch.setattr(wb, "write_document_reference",
                        lambda pid, sbar, iso, token: {"id": "dr-1", "status": "current", "type": "SBAR"})
    r = client.post("/api/v1/patients/P-1/writeback/sbar", headers=doctor_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["written"] is True and d["id"] == "dr-1" and r.json()["meta"]["aiFlag"] is True


def test_writeback_endpoint(client, doctor_headers, monkeypatch):
    from twin.clients.his import HISClient
    import twin.writeback as wb
    monkeypatch.setattr(HISClient, "fhir_read", lambda self, r, i: {"gender": "male", "birthDate": "1970-01-01"})
    monkeypatch.setattr(HISClient, "fhir_search", lambda self, r, **k: {"entry": []})
    monkeypatch.setattr(wb, "user_token", lambda uid, pid: "USERTOK")
    monkeypatch.setattr(wb, "write_risk_assessment",
                        lambda pid, base, iso, token: {"id": "ra-1", "status": "final", "predictions": 1, "methods": "ASCVD-PCE"})
    r = client.post("/api/v1/patients/00000000-0000-4000-a000-000000d00008/writeback/risk", headers=doctor_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["written"] is True and d["id"] == "ra-1"
    assert r.json()["meta"]["aiFlag"] is True


def test_writeback_requires_smart_session(client, doctor_headers, monkeypatch):
    # SMART 토큰 없으면(fakeredis 비어있음) 403 SMART_SESSION_REQUIRED — IDOR 방지
    from twin.clients.his import HISClient
    monkeypatch.setattr(HISClient, "fhir_read", lambda self, r, i: {"gender": "male", "birthDate": "1970-01-01"})
    monkeypatch.setattr(HISClient, "fhir_search", lambda self, r, **k: {"entry": []})
    r = client.post("/api/v1/patients/00000000-0000-4000-a000-000000d00008/writeback/risk", headers=doctor_headers)
    assert r.status_code == 403 and r.json()["error"]["code"] == "SMART_SESSION_REQUIRED"


# ── _get_token (SMART client_credentials, 캐시) ──
class _Resp:
    def __init__(self, status_code, json_body=None, text=None, headers=None):
        self.status_code = status_code
        self._json = json_body if json_body is not None else {}
        self.text = text if text is not None else ""
        self.headers = headers or {}

    def json(self):
        return self._json


def _reset_token_cache():
    import twin.writeback as wb
    wb._token_cache["value"] = None
    wb._token_cache["exp"] = 0.0


def test_get_token_missing_secret(monkeypatch):
    import pytest

    import twin.writeback as wb
    from twin.writeback import WritebackError
    _reset_token_cache()
    monkeypatch.setattr(wb.settings, "twin_smart_client_secret", "", raising=False)
    with pytest.raises(WritebackError, match="client_secret"):
        wb._get_token()


def test_get_token_success_and_cache(monkeypatch):
    import twin.writeback as wb
    _reset_token_cache()
    monkeypatch.setattr(wb.settings, "twin_smart_client_secret", "sec", raising=False)
    monkeypatch.setattr(wb.settings, "twin_smart_client_id", "cid", raising=False)
    calls = []

    def fake_post(url, **kw):
        calls.append(url)
        return _Resp(201, {"access_token": "TOK", "expires_in": 300})   # HIS는 201
    monkeypatch.setattr(wb.httpx, "post", fake_post)
    assert wb._get_token() == "TOK"
    # 두 번째 호출은 캐시 사용 → httpx.post 추가 호출 없음
    assert wb._get_token() == "TOK"
    assert len(calls) == 1


def test_get_token_failure_no_body_leak(monkeypatch):
    import pytest

    import twin.writeback as wb
    from twin.writeback import WritebackError
    _reset_token_cache()
    monkeypatch.setattr(wb.settings, "twin_smart_client_secret", "sec", raising=False)
    monkeypatch.setattr(wb.httpx, "post", lambda url, **kw: _Resp(401, {"error": "bad"}))
    with pytest.raises(WritebackError, match="토큰 발급 실패 401"):
        wb._get_token()


# ── write_risk_assessment / write_document_reference (HIS FHIR POST) ──
def test_write_risk_assessment_success(monkeypatch):
    import twin.writeback as wb
    captured = {}

    def fake_post(url, **kw):
        captured["url"] = url
        captured["auth"] = kw["headers"]["Authorization"]
        return _Resp(201, {"id": "ra-99", "status": "final"},
                     text='{"id":"ra-99"}',
                     headers={"content-type": "application/fhir+json"})
    monkeypatch.setattr(wb.httpx, "post", fake_post)
    out = wb.write_risk_assessment("P-1", {"ascvd10yrPct": 5.0, "disclaimer": "x"},
                                   "2026-06-21T00:00:00Z", "USERTOK")
    assert out["id"] == "ra-99" and out["status"] == "final"
    assert out["predictions"] == 1 and "ASCVD-PCE" in out["methods"]
    assert captured["url"].endswith("/RiskAssessment")
    assert captured["auth"] == "Bearer USERTOK"


def test_write_risk_assessment_consent_403(monkeypatch):
    import pytest

    import twin.writeback as wb
    from twin.writeback import ConsentRequired
    monkeypatch.setattr(wb.httpx, "post", lambda url, **kw: _Resp(403, text="consent required"))
    with pytest.raises(ConsentRequired):
        wb.write_risk_assessment("P-1", {"ascvd10yrPct": 5.0}, "2026-06-21T00:00:00Z", "T")


def test_write_risk_assessment_error_truncates_body(monkeypatch):
    import pytest

    import twin.writeback as wb
    from twin.writeback import WritebackError
    monkeypatch.setattr(wb.httpx, "post", lambda url, **kw: _Resp(500, text="E" * 500))
    with pytest.raises(WritebackError, match="write 실패 500"):
        wb.write_risk_assessment("P-1", {"ascvd10yrPct": 5.0}, "2026-06-21T00:00:00Z", "T")


def test_write_risk_assessment_non_json_response(monkeypatch):
    # content-type이 fhir+json 아니고 본문이 {로 시작 안 하면 빈 dict → id None
    import twin.writeback as wb
    monkeypatch.setattr(wb.httpx, "post",
                        lambda url, **kw: _Resp(200, text="OK", headers={"content-type": "text/plain"}))
    out = wb.write_risk_assessment("P-1", {"ascvd10yrPct": 5.0}, "2026-06-21T00:00:00Z", "T")
    assert out["id"] is None and out["status"] == "final"


def test_write_document_reference_success(monkeypatch):
    import twin.writeback as wb
    captured = {}

    def fake_post(url, **kw):
        captured["url"] = url
        return _Resp(201, {"id": "dr-7", "status": "current"}, text='{"id":"dr-7"}')
    monkeypatch.setattr(wb.httpx, "post", fake_post)
    out = wb.write_document_reference("P-1", {"S": "s", "B": "b", "A": "a", "R": "r"},
                                      "2026-06-21T00:00:00Z", "USERTOK")
    assert out["id"] == "dr-7" and out["status"] == "current" and out["type"] == "SBAR"
    assert captured["url"].endswith("/DocumentReference")


def test_write_document_reference_consent_403(monkeypatch):
    import pytest

    import twin.writeback as wb
    from twin.writeback import ConsentRequired
    monkeypatch.setattr(wb.httpx, "post", lambda url, **kw: _Resp(403, text="동의 필요"))
    with pytest.raises(ConsentRequired):
        wb.write_document_reference("P-1", {"S": "s"}, "2026-06-21T00:00:00Z", "T")


def test_write_document_reference_error(monkeypatch):
    import pytest

    import twin.writeback as wb
    from twin.writeback import WritebackError
    monkeypatch.setattr(wb.httpx, "post", lambda url, **kw: _Resp(422, text="bad resource"))
    with pytest.raises(WritebackError, match="write 실패 422"):
        wb.write_document_reference("P-1", {"S": "s"}, "2026-06-21T00:00:00Z", "T")


def test_build_soap_document_structure():
    """경과 SOAP DocumentReference — type=SOAP·트윈 플래그·S/O/A/P 본문."""
    from twin.writeback import build_soap_document
    d = build_soap_document("P-9", {"S": "상황", "O": "활력", "A": "평가", "P": "계획"}, "2026-06-22T00:00:00Z")
    assert d["resourceType"] == "DocumentReference"
    assert d["type"]["coding"][0]["code"] == "SOAP"
    assert d["meta"]["tag"][0]["code"] == "machine-generated"
    assert d["extension"][0]["valueBoolean"] is True
    assert d["subject"]["reference"] == "Patient/P-9"
    decoded = base64.b64decode(d["content"][0]["attachment"]["data"]).decode()
    assert "O(객관): 활력" in decoded and "P(계획): 계획" in decoded


def test_write_soap_note_consent_403(monkeypatch):
    import pytest

    import twin.writeback as wb
    from twin.writeback import ConsentRequired
    monkeypatch.setattr(wb.httpx, "post", lambda url, **kw: _Resp(403, text="patient consent missing"))
    with pytest.raises(ConsentRequired):
        wb.write_soap_note("P-1", {"S": "x"}, "2026-06-22T00:00:00Z", "T")


def test_writeback_soap_empty_400(client, doctor_headers):
    r = client.post("/api/v1/patients/P-1/writeback/soap", json={"S": "", "O": "", "A": "", "P": ""}, headers=doctor_headers)
    assert r.status_code == 400 and r.json()["error"]["code"] == "EMPTY_SOAP"


def test_writeback_soap_endpoint(client, doctor_headers, monkeypatch):
    import twin.writeback as wb
    monkeypatch.setattr(wb, "user_token", lambda uid, pid: "USERTOK")
    monkeypatch.setattr(wb, "write_soap_note",
                        lambda pid, soap, iso, token: {"id": "soap-1", "status": "current", "type": "SOAP"})
    r = client.post("/api/v1/patients/P-1/writeback/soap",
                    json={"S": "66M", "O": "BP 150", "A": "고위험", "P": "스타틴"}, headers=doctor_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["written"] is True and d["id"] == "soap-1" and r.json()["meta"]["aiFlag"] is True


# ── SOUP-20: POST 전 FHIR R4B 구조 검증(fail-closed) ──
def test_validate_fhir_accepts_built_resources():
    """트윈 3개 빌더 산출물은 R4B 구조 검증 통과(정상 write 경로 무영향)."""
    from twin.writeback import (_validate_fhir, build_document_reference,
                                build_risk_assessment, build_soap_document)
    base = {"kcvdAscvd10yrPct": 8.2, "preventAscvd10yrPct": 9.1, "ascvd10yrPct": 12.0,
            "egfr": 72, "ckdStage": "G2", "riskIndex": 5, "riskLevel": "medium", "disclaimer": "참고용"}
    _validate_fhir(build_risk_assessment("P-1", base, "2026-07-06T00:00:00Z"))
    _validate_fhir(build_document_reference("P-1", {"S": "s", "B": "b", "A": "a", "R": "r"}, "2026-07-06T00:00:00Z"))
    _validate_fhir(build_soap_document("P-1", {"S": "s", "O": "o", "A": "a", "P": "p"}, "2026-07-06T00:00:00Z"))


def test_fhir_validator_is_actually_installed():
    """SOUP-20 검증기가 이 환경에 **실제로 탑재**됐는지 — 게이트가 무력한지부터 가른다.

    `_validate_fhir`은 ImportError를 soft-skip한다(배포 이슈가 임상 write를 막지 않도록).
    그래서 검증기가 없으면 아래 malformed 테스트들이 "DID NOT RAISE"로 실패하는데,
    그 메시지만으로는 **검증 로직 결함인지 설치 결함인지 구분되지 않는다**(실제로 CI에서
    그렇게 실패했다·2026-07-25 run 30135758146). 이 테스트가 그 분기를 먼저 확정한다.
    """
    import importlib.metadata as md

    from twin.writeback import validator_available
    if not validator_available():
        try:
            ver = md.version("fhir.resources")
        except Exception:  # noqa: BLE001
            ver = "미설치"
        raise AssertionError(
            f"FHIR 구조 검증기 미탑재 — writeback 안전 게이트(SOUP-20)가 soft-skip으로 무력화된 환경입니다. "
            f"fhir.resources={ver}. requirements.txt 핀 설치를 확인하세요(설치 결함이지 검증 로직 결함이 아님)."
        )


def test_validate_fhir_rejects_malformed():
    """필수필드 누락·미지원 타입 → WritebackError(의료기록 오염 차단)."""
    import pytest
    from twin.writeback import WritebackError, _validate_fhir, build_risk_assessment
    ra = build_risk_assessment("P-1", {"ascvd10yrPct": 5.0, "disclaimer": "x"}, "2026-07-06T00:00:00Z")
    bad = {k: v for k, v in ra.items() if k != "status"}          # required status 제거
    with pytest.raises(WritebackError, match="검증 실패"):
        _validate_fhir(bad)
    with pytest.raises(WritebackError, match="미지원 resourceType"):
        _validate_fhir({"resourceType": "Bundle"})


def test_write_blocks_post_on_invalid_resource(monkeypatch):
    """fail-closed 배선 확인 — 빌더가 malformed면 POST 전 차단(httpx 미호출)."""
    import pytest
    import twin.writeback as wb
    from twin.writeback import WritebackError
    monkeypatch.setattr(wb, "build_risk_assessment",
                        lambda pid, base, iso: {"resourceType": "RiskAssessment"})  # status 등 누락
    called = {"post": False}
    monkeypatch.setattr(wb.httpx, "post", lambda *a, **k: called.__setitem__("post", True))
    with pytest.raises(WritebackError, match="검증 실패"):
        wb.write_risk_assessment("P-1", {"ascvd10yrPct": 5.0}, "2026-07-06T00:00:00Z", "TOK")
    assert called["post"] is False   # 검증 실패 → POST 도달 안 함


def test_403_without_consent_signal_is_authz_error(monkeypatch):
    """결함 수정 회귀 — 동의 신호 없는 403(스코프/토큰/ACL)은 ConsentRequired가 아니라 WritebackError.

    이전엔 모든 403을 동의로 오분류 → 라우터가 200 written:false로 인가 실패를 숨겼다.
    """
    import pytest

    import twin.writeback as wb
    from twin.writeback import ConsentRequired, WritebackError
    monkeypatch.setattr(wb.httpx, "post", lambda url, **kw: _Resp(403, text="insufficient scope"))
    with pytest.raises(WritebackError) as ei:
        wb.write_risk_assessment("P-1", {"ascvd10yrPct": 5.0}, "2026-06-21T00:00:00Z", "T")
    assert not isinstance(ei.value, ConsentRequired)   # 동의 아님·인가 실패로 표면화
