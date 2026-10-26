"""_factors() FHIR Observation 추출 + project() 결선 단위 테스트(검토 보완 P0 갭).

기존엔 project() 직접 호출만 검증되고 patients._factors/_obs_value 추출 경로는 미테스트였음.
"""
from twin.routers.patients import _factors, _obs_value


def _obs(text, value):
    return {"code": {"text": text}, "valueQuantity": {"value": value}}


def _patient(gender="male", birth="1970-01-01"):
    return {"gender": gender, "birthDate": birth}


def test_factors_extracts_lipids_and_kcvd_inputs():
    obs = [
        _obs("Total Cholesterol", 200), _obs("HDL", 45), _obs("LDL", 120),
        _obs("Creatinine", 1.0), _obs("HbA1c", 7.2),
        _obs("Triglyceride", 260), _obs("Microalbumin (urine)", 85),
    ]
    f = _factors(_patient(), obs)
    assert f["total_chol"] == 200 and f["hdl"] == 45
    assert f["triglycerides"] == 260            # K-CVD 남성식 TG
    assert f["urine_protein"] == 2              # microalbumin 85 → 딥스틱 서수 trace(2)
    assert f["diabetes"] is True               # HbA1c 7.2 ≥ 6.5
    assert f["sex"] == "male"


def test_factors_missing_optional_inputs_are_none():
    obs = [_obs("Total Cholesterol", 180), _obs("HDL", 50)]
    f = _factors(_patient(), obs)
    assert f["triglycerides"] is None          # TG 없음 → None(엔진이 중립 가정)
    assert f["urine_protein"] is None          # microalbumin 없음 → None
    assert f["diabetes"] is False              # HbA1c 없음


def test_obs_value_substring_match_does_not_overmatch():
    """'tg' 부분일치 오매칭 점검 — 무관 관측명에 'tg'가 없으면 미스."""
    obs = [_obs("Weight", 70), _obs("Height", 175)]
    assert _obs_value(obs, "triglyceride", "tg") is None
    # 실제 TG 명칭은 매칭
    assert _obs_value([_obs("TG", 200)], "triglyceride", "tg") == 200


def test_obs_value_ignores_near_analyte_contaminants():
    """근연 분석물질 오염 배제 — 'HDL'≠'Non-HDL', 'LDL'≠'VLDL', 'microalbumin'≠'ACR 비'.
    오염 시 심혈관 위험 과소평가(거짓 고 HDL)·지질/알부민뇨 왜곡 발생."""
    bundle = [
        _obs("Non-HDL Cholesterol", 155), _obs("HDL Cholesterol", 45),
        _obs("VLDL Cholesterol", 28), _obs("LDL Cholesterol", 130),
        _obs("Microalbumin/Creatinine ratio", 320), _obs("Microalbumin", 40),
    ]
    assert _obs_value(bundle, "hdl") == 45           # Non-HDL 155에 오염 안 됨
    assert _obs_value(bundle, "ldl") == 130          # VLDL 28에 오염 안 됨
    assert _obs_value(bundle, "microalbumin") == 40  # ACR 비 320에 오염 안 됨
    # 오염원만 있고 진짜 분석물질 부재 → None(거짓 값 반환 금지)
    assert _obs_value([_obs("Non-HDL Cholesterol", 155)], "hdl") is None
    assert _obs_value([_obs("VLDL Cholesterol", 28)], "ldl") is None
    assert _obs_value([_obs("Microalbumin/Creatinine ratio", 320)], "microalbumin") is None
    # 티로글로불린 항체(TgAb)가 'tg' 부분매칭으로 triglyceride 오염 금지(K-CVD 남성식 왜곡)
    assert _obs_value([_obs("Thyroglobulin Ab (TgAb)", 12.5)], "triglyceride", "tg") is None
    # 진짜 명칭 변형은 여전히 매칭
    assert _obs_value([_obs("HDL-C", 50)], "hdl") == 50
    assert _obs_value([_obs("Direct LDL", 110)], "ldl") == 110
    assert _obs_value([_obs("TG", 180)], "triglyceride", "tg") == 180


def test_factors_feed_into_project_kcvd():
    """end-to-end: _factors → project()가 K-CVD를 산출하고 TG/요단백 반영."""
    from twin.risk.clinical import project
    obs = [
        _obs("Total Cholesterol", 200), _obs("HDL", 45), _obs("Creatinine", 1.0),
        _obs("Triglyceride", 400), _obs("Microalbumin (urine)", 500),
    ]
    f = _factors(_patient(), obs)
    f["sbp"] = 140   # _factors는 sbp=None, 호출부가 vitals로 주입 — 테스트에선 직접
    r = project(**f)
    assert r["kcvdAscvd10yrPct"] is not None
    # TG·요단백 실측 반영 → 가정 목록 비어야
    assert r["kcvdInputsAssumed"] == []
