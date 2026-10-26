"""AHA PREVENT — 참조 vignette 교차검증 + 임상 불변식.

계수·함수형태는 PooledCohort 오픈소스서 프로그램적 추출. 참조 vignette(preventr 문서
50F→ASCVD 9.2%·총CVD 14.7%·HF 8.1%)를 *정확히 재현*해야 함(정확성 수용 게이트).
"""
import twin.risk.clinical_prevent as pv
from twin.risk.clinical_prevent import (
    REFERENCE_VIGNETTE,
    available,
    non_hdl,
    prevent_risk,
)


def _vig(outcome, horizon=10):
    i = REFERENCE_VIGNETTE["input"]
    return prevent_risk(age=i["age"], sex=i["sex"], total_chol=i["total_chol"], hdl=i["hdl"],
                        sbp=i["sbp"], egfr=i["egfr"], bmi=i["bmi"], diabetes=i["diabetes"],
                        smoker=i["smoker"], treated_bp=i["treated_bp"], statin=i["statin"],
                        outcome=outcome, horizon=horizon)


# ── 참조 vignette 교차검증(정확성 수용 게이트) ──
def test_reference_vignette_10yr():
    exp = REFERENCE_VIGNETTE["expected"][10]
    assert abs(_vig("ascvd") - exp["ascvd"]) <= 0.2     # 9.2 정확 재현
    assert abs(_vig("cvd") - exp["cvd"]) <= 0.2         # 14.7
    assert abs(_vig("hf") - exp["hf"]) <= 0.2           # 8.1


def test_reference_vignette_30yr():
    exp = REFERENCE_VIGNETTE["expected"][30]
    assert abs(_vig("ascvd", 30) - exp["ascvd"]) <= 0.2  # 35.4
    assert abs(_vig("cvd", 30) - exp["cvd"]) <= 0.2      # 53.0
    assert abs(_vig("hf", 30) - exp["hf"]) <= 0.2        # 39.0


def test_30yr_greater_than_10yr():
    """30년 위험 > 10년 위험(장기 누적)."""
    assert _vig("ascvd", 30) > _vig("ascvd", 10)


# ── HbA1c add-on(당뇨 정밀화) 교차검증 ──
def test_hba1c_addon_vignette():
    """PooledCohort 테스트: 50세 당뇨·hba1c 7.5 → ASCVD F 8.35%·M 9.37%(add-on)."""
    base = dict(age=50, total_chol=200, hdl=45, sbp=160, egfr=90, bmi=35,
                diabetes=True, smoker=False, treated_bp=True, statin=False)
    f = prevent_risk(sex="F", hba1c=7.5, **base)
    m = prevent_risk(sex="M", hba1c=7.5, **base)
    assert abs(f - 8.35) <= 0.1 and abs(m - 9.37) <= 0.1


def test_hba1c_changes_result_vs_base():
    """hba1c 제공 시 add-on 모델 → base와 다른 산출(당뇨 정밀화)."""
    base = dict(age=55, sex="M", total_chol=220, hdl=40, sbp=150, egfr=70, diabetes=True)
    assert prevent_risk(hba1c=9.0, **base) != prevent_risk(**base)


def test_bmi_affects_hf():
    """실 BMI(비만) → HF 위험↑(가정 30 대비). 활력 배선의 가치."""
    base = dict(age=60, sex="M", total_chol=220, hdl=40, sbp=150, egfr=70,
                diabetes=True, outcome="hf")
    assert prevent_risk(bmi=35, **base) > prevent_risk(bmi=22, **base)


def test_project_bmi_measured_flag():
    """project()가 실 BMI 사용 여부를 bmiMeasured로 표기."""
    from twin.risk.clinical import project
    r = project(age=60, sex="M", creatinine=1.0, sbp=150, hdl=40, total_chol=220,
                diabetes=True, bmi=33)
    assert r["bmiMeasured"] is True
    assert project(age=60, sex="M", creatinine=1.0, sbp=150, hdl=40,
                   total_chol=220, diabetes=True)["bmiMeasured"] is False


def test_engine_active():
    assert available() is True


# ── 비HDL ──
def test_non_hdl():
    assert non_hdl(200, 45) == 155.0


# ── 임상 불변식(실 계수 단조성) ──
def _k(**kw):
    base = dict(age=55, sex="M", total_chol=200, hdl=50, sbp=140, egfr=90, diabetes=False)
    return prevent_risk(**{**base, **kw})


def test_monotonic_risk_factors():
    b = _k()
    assert _k(age=70) > b                  # 고령 ↑
    assert _k(sbp=180) > b                 # 고혈압 ↑
    assert _k(total_chol=280) > b          # 비HDL ↑ → ↑
    assert _k(diabetes=True) > b           # 당뇨 ↑
    assert _k(smoker=True) > b             # 흡연 ↑
    assert _k(egfr=40) > b                 # 신기능 저하 ↑


def test_hdl_protective():
    assert _k(hdl=70) < _k(hdl=35)         # HDL ↑ → 위험 ↓


def test_statin_lowers_risk():
    assert _k(statin=True) < _k(statin=False)


def test_output_bounded():
    r = prevent_risk(age=79, sex="M", total_chol=320, hdl=20, sbp=200, egfr=20,
                     diabetes=True, smoker=True, treated_bp=True)
    assert 0.0 <= r <= 100.0


# ── 입력/게이트 ──
def test_missing_egfr_returns_none():
    assert prevent_risk(age=55, sex="M", total_chol=200, hdl=50, sbp=140, egfr=None) is None


def test_unknown_outcome_returns_none():
    assert prevent_risk(age=55, sex="M", total_chol=200, hdl=50, sbp=140, egfr=90,
                        outcome="stroke") is None   # 미적재 결과


def test_age_out_of_range_returns_none():
    """PREVENT 검증 연령 30~79 밖 → None(외삽 거부)."""
    assert prevent_risk(age=80, sex="M", total_chol=200, hdl=50, sbp=140, egfr=90) is None
    assert prevent_risk(age=29, sex="M", total_chol=200, hdl=50, sbp=140, egfr=90) is None
    assert prevent_risk(age=30, sex="M", total_chol=200, hdl=50, sbp=140, egfr=90) is not None
    assert prevent_risk(age=79, sex="M", total_chol=200, hdl=50, sbp=140, egfr=90) is not None


def test_unknown_horizon_returns_none():
    assert prevent_risk(age=55, sex="M", total_chol=200, hdl=50, sbp=140, egfr=90,
                        horizon=5) is None      # 미지원 호라이즌


def test_safety_gate_deactivates(monkeypatch):
    """검증 플래그 내리면 산출 차단(회귀 안전망)."""
    monkeypatch.setattr(pv, "_COEF_VERIFIED", False)
    assert available() is False
    assert prevent_risk(age=55, sex="M", total_chol=200, hdl=50, sbp=140, egfr=90) is None
