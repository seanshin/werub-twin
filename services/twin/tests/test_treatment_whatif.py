"""A4 치료 중재 What-if — 시나리오 프리셋 + 전 위험모델 델타."""
from twin.risk.clinical import project, treatment_scenarios, whatif


def _high_risk():
    return project(age=60, sex="M", creatinine=1.0, hba1c=8.0, sbp=160,
                   hdl=40, total_chol=240, smoker=True, diabetes=True)


def test_scenarios_applicable_to_high_risk():
    sc = treatment_scenarios(_high_risk())
    assert set(sc) == {"smoking_cessation", "bp_control", "glycemic_control", "statin"}


def test_smoking_cessation_lowers_ascvd():
    sc = treatment_scenarios(_high_risk())
    d = sc["smoking_cessation"]["delta"]
    assert d["ascvd10yrPct"] < 0          # 금연 → ASCVD 감소
    assert d.get("preventAscvd10yrPct", 0) <= 0


def test_bp_control_lowers_risk():
    sc = treatment_scenarios(_high_risk())
    d = sc["bp_control"]["delta"]
    assert d["ascvd10yrPct"] < 0          # 강압(목표130·치료) → 감소
    assert sc["bp_control"]["changes"]["sbp"] == 130


def test_statin_lowers_cholesterol_and_risk():
    sc = treatment_scenarios(_high_risk())
    st = sc["statin"]
    assert st["changes"]["total_chol"] == round(240 * 0.75, 1)
    assert st["delta"]["ascvd10yrPct"] < 0


def test_non_applicable_patient_few_scenarios():
    """비흡연·정상혈압·비당뇨 → 콜레스테롤(스타틴)만 적용."""
    base = project(age=55, sex="F", creatinine=0.8, sbp=118, hdl=60, total_chol=180, smoker=False)
    sc = treatment_scenarios(base)
    assert "smoking_cessation" not in sc and "bp_control" not in sc
    assert "glycemic_control" not in sc


def test_whatif_delta_covers_multi_model():
    base = _high_risk()
    wf = whatif(base, {"smoker": False})
    # 델타가 PREVENT·UKPDS 등 다모델 지표 포함(egfr/riskIndex만이 아님)
    assert "ascvd10yrPct" in wf["delta"]
    assert any(k.startswith("prevent") for k in wf["delta"])
