"""#7 흡연 사전배선 — FHIR 흡연 Observation 파싱 + 위험엔진 결선.

HIS가 LOINC 72166-2 노출 시 트윈이 즉시 결선되도록 사전배선. 부재 시 현행(비흡연 가정) 유지.
"""
from twin.risk.clinical import project
from twin.routers.patients import _factors, _smoker_from_obs


def _smoking_obs(*, code=None, text=None, loinc=True):
    """흡연 Observation FHIR 리소스 빌더."""
    o = {"code": {"coding": ([{"code": "72166-2", "display": "Tobacco smoking status"}] if loinc else []),
                  "text": "Tobacco smoking status"}}
    vcc = {}
    if code:
        vcc["coding"] = [{"system": "http://snomed.info/sct", "code": code}]
    if text:
        vcc["text"] = text
    o["valueCodeableConcept"] = vcc
    return o


def test_snomed_current_smoker():
    assert _smoker_from_obs([_smoking_obs(code="449868002")]) == (True, True)   # current every day


def test_snomed_former_and_never():
    assert _smoker_from_obs([_smoking_obs(code="8517006")]) == (False, True)    # former
    assert _smoker_from_obs([_smoking_obs(code="266919005")]) == (False, True)  # never


def test_text_fallback_current_former():
    assert _smoker_from_obs([_smoking_obs(text="Current every day smoker")]) == (True, True)
    assert _smoker_from_obs([_smoking_obs(text="Former smoker")]) == (False, True)
    assert _smoker_from_obs([_smoking_obs(text="Never smoker")]) == (False, True)


def test_absent_observation_assumes_nonsmoker():
    # 흡연 Observation 부재 → (False, False)=비흡연 가정(현행 유지)
    assert _smoker_from_obs([{"code": {"text": "HbA1c"}, "valueQuantity": {"value": 6.0}}]) == (False, False)
    assert _smoker_from_obs([]) == (False, False)


def test_unparseable_value_conservative():
    # 흡연 Observation은 있으나 값 해석 불가 → (False, False) 보수적 미지
    assert _smoker_from_obs([_smoking_obs(code="999999")]) == (False, False)


def test_factors_includes_smoker():
    patient = {"birthDate": "1970-01-01", "gender": "male"}
    f = _factors(patient, [_smoking_obs(code="449868002")])
    assert f["smoker"] is True and f["smoker_known"] is True
    f2 = _factors(patient, [])
    assert f2["smoker"] is False and f2["smoker_known"] is False


def test_project_smoker_assumed_flag():
    base = dict(age=55, sex="M", total_chol=200, hdl=45, sbp=140)
    # 흡연 미제공 → smokerAssumed True
    assert project(**base)["smokerAssumed"] is True
    # 흡연 실측 → smokerAssumed False
    assert project(**base, smoker=True, smoker_known=True)["smokerAssumed"] is False


def test_project_smoker_changes_risk():
    """흡연 결선이 실제 위험을 바꾸는지(엔진 통합 확인)."""
    base = dict(age=55, sex="M", total_chol=220, hdl=40, sbp=145)
    non = project(**base, smoker=False, smoker_known=True)["ascvd10yrPct"]
    smk = project(**base, smoker=True, smoker_known=True)["ascvd10yrPct"]
    assert smk is not None and non is not None and smk > non  # 흡연자 위험↑
