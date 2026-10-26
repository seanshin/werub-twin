"""SCORE2 Asia-Pacific — 활성(2026-07-06) 회귀·게이트 검증.

계수: SCORE2 2021 유럽 β·S0(양성) — CRAN RiskScorescvd 16_SCORE2-Asia-Pacific_func.R 전사.
한국 Low region scale1/scale2: SCORE2-AP 2025 supplement Table 5(양성별).
worked example(전사 정확성 게이트): 50M·Low·흡연·비당뇨·SBP140·TC5.5·HDL1.3 mmol/L → 10.3%.
"""
import twin.risk.clinical_score2ap as s2
from twin.risk.clinical import project
from twin.risk.clinical_score2ap import coefficients_available, score2ap_cvd_10yr

_MG = 0.02586                       # mmol/L → mg/dL(트윈 입력 단위)
_TC55 = round(5.5 / _MG, 1)         # 5.5 mmol/L ≈ 212.7 mg/dL
_HDL13 = round(1.3 / _MG, 1)        # 1.3 mmol/L ≈ 50.3 mg/dL


def test_score2ap_active():
    assert coefficients_available() is True
    assert s2._COEF_VERIFIED is True
    assert set(s2._BETA) == {"M", "F"}          # 양성 계수 확보
    assert s2._BETA["M"]["s0"] == 0.9605 and s2._BETA["F"]["s0"] == 0.9776


def test_score2ap_worked_example():
    """전사 정확성 게이트 — AP 논문/R패키지 예제 정확 재현(50M·Low·흡연 → 10.3%)."""
    r = score2ap_cvd_10yr(age=50, sex="male", total_chol=_TC55, hdl=_HDL13,
                          sbp=140, smoker=True, diabetes=False)
    assert r == 10.3


def test_score2ap_diabetes_gate():
    """모델 의도: 비당뇨 스크리닝 — 당뇨는 None(SCORE2-Diabetes 별도)."""
    assert score2ap_cvd_10yr(age=50, sex="male", total_chol=_TC55, hdl=_HDL13,
                             sbp=140, smoker=True, diabetes=True) is None


def test_score2ap_female_produced():
    r = score2ap_cvd_10yr(age=50, sex="female", total_chol=_TC55, hdl=_HDL13, sbp=140, smoker=True)
    assert r is not None and 0.0 < r < 100.0


def test_score2ap_monotonic():
    def k(**kw):
        base = dict(age=55, sex="male", total_chol=210, hdl=45, sbp=130)
        return score2ap_cvd_10yr(**{**base, **kw})
    b = k()
    assert k(age=65) > b
    assert k(sbp=170) > b
    assert k(smoker=True) > b
    assert k(hdl=70) < k(hdl=35)


def test_score2ap_age_and_sex_gates():
    assert score2ap_cvd_10yr(age=75, sex="male", total_chol=210, hdl=45, sbp=130) is None   # >69
    assert score2ap_cvd_10yr(age=39, sex="male", total_chol=210, hdl=45, sbp=130) is None   # <40
    assert score2ap_cvd_10yr(age=55, sex="U", total_chol=210, hdl=45, sbp=130) is None      # 성별 불명


def test_score2ap_verification_gate_defense_in_depth(monkeypatch):
    """2차 안전 게이트: _COEF_VERIFIED=False로 되돌리면 계수 있어도 비활성(fail-safe)."""
    monkeypatch.setattr(s2, "_COEF_VERIFIED", False)
    assert coefficients_available() is False
    assert score2ap_cvd_10yr(age=55, sex="male", total_chol=210, hdl=45, sbp=130) is None


def test_project_includes_score2ap():
    """project()가 비당뇨 성인에 SCORE2-AP 산출 + §7 검증요약 포함."""
    r = project(age=60, sex="M", creatinine=1.0, sbp=140, hdl=45, total_chol=200)
    assert r["score2apAvailable"] is True
    assert r["score2apCvd10yrPct"] is not None
    assert "SCORE2-AP" in r["modelValidation"]
    assert r["modelValidation"]["SCORE2-AP"]["level"] == "검증"


def test_project_score2ap_none_for_diabetic():
    """당뇨 환자 → SCORE2-AP None + §7 요약에서 제외."""
    r = project(age=60, sex="M", creatinine=1.0, sbp=140, hdl=45, total_chol=200, diabetes=True)
    assert r["score2apCvd10yrPct"] is None
    assert "SCORE2-AP" not in r["modelValidation"]
