"""P5-1 임상 위험엔진 테스트 (CKD-EPI eGFR + 종합지수)."""
from twin.risk import clinical


def test_egfr_ckd_epi_male_known():
    # 남 50세, Cr 1.0 → CKD-EPI 2021 ≈ 91~93
    e = clinical.egfr_ckd_epi_2021(1.0, 50, "M")
    assert 88 <= e <= 96
    assert clinical.ckd_stage(e) in ("G1", "G2")


def test_egfr_female_lower_than_male():
    m = clinical.egfr_ckd_epi_2021(1.0, 50, "M")
    f = clinical.egfr_ckd_epi_2021(1.0, 50, "F")
    assert f < m  # 동일 Cr에서 여성 보정


def test_egfr_worsens_with_higher_creatinine():
    assert clinical.egfr_ckd_epi_2021(2.0, 50, "M") < clinical.egfr_ckd_epi_2021(1.0, 50, "M")


def test_risk_index_monotonic_hba1c():
    lo = clinical.risk_index(age=60, hba1c=6.0, sbp=120, ldl=100)["score"]
    hi = clinical.risk_index(age=60, hba1c=9.5, sbp=120, ldl=100)["score"]
    assert hi > lo


def test_ascvd_pce_known_cases():
    from twin.risk.clinical_pce import ascvd_pce_10yr
    # 55세 여성 비흡연·비당뇨, TC213 HDL50 SBP120 미치료 → ACC/AHA ≈ 2.1%
    w = ascvd_pce_10yr(age=55, sex="F", total_chol=213, hdl=50, sbp=120)
    assert 1.0 <= w <= 4.0, w
    # 동 남성 → ≈ 5~6%
    m = ascvd_pce_10yr(age=55, sex="M", total_chol=213, hdl=50, sbp=120)
    assert 3.0 <= m <= 9.0, m
    assert m > w


def test_ascvd_monotonic_smoker_diabetes():
    from twin.risk.clinical_pce import ascvd_pce_10yr
    base = ascvd_pce_10yr(age=60, sex="M", total_chol=240, hdl=40, sbp=140)
    smk = ascvd_pce_10yr(age=60, sex="M", total_chol=240, hdl=40, sbp=140, smoker=True)
    dm = ascvd_pce_10yr(age=60, sex="M", total_chol=240, hdl=40, sbp=140, diabetes=True)
    assert smk > base and dm > base


def test_project_includes_ascvd():
    p = clinical.project(age=66, sex="M", creatinine=1.0, hba1c=7.8, total_chol=248, hdl=42, diabetes=True)
    assert p["ascvd10yrPct"] is not None and p["egfr"] is not None


def test_ukpds56_chd_plausible_and_monotonic():
    from twin.risk.clinical_pce import ukpds56_chd_10yr
    # 60세 남 당뇨 HbA1c8 SBP140 TC/HDL=5 → 10년 CHD 약 15~35%
    hi = ukpds56_chd_10yr(age=60, sex="M", hba1c=8.0, sbp=140, total_chol=200, hdl=40)
    assert 10 <= hi <= 40, hi
    # 50세 여 양호 → 낮음
    lo = ukpds56_chd_10yr(age=50, sex="F", hba1c=6.5, sbp=120, total_chol=175, hdl=50)
    assert lo < hi and lo < 10
    # HbA1c↑ → 위험↑
    assert ukpds56_chd_10yr(age=60, sex="M", hba1c=10, sbp=140, total_chol=200, hdl=40) > hi


def test_ukpds_only_for_diabetics():
    nondm = clinical.project(age=66, sex="M", creatinine=1.0, hba1c=5.8, total_chol=200, hdl=50, diabetes=False)
    assert nondm["ukpdsChd10yrPct"] is None


def test_pediatric_no_adult_models():
    # 5세 소아 → 성인 위험모델 미적용
    p = clinical.project(age=5, sex="F", creatinine=0.4, hba1c=7.8, total_chol=200, hdl=50, diabetes=True)
    assert p["pediatric"] is True
    assert p["ascvd10yrPct"] is None and p["egfr"] is None and p["ukpdsChd10yrPct"] is None
    assert p["riskIndex"] is None and p["note"]
    # 성인은 정상 산출
    a = clinical.project(age=55, sex="F", creatinine=1.0, hba1c=7.0, total_chol=213, hdl=50, diabetes=True)
    assert a["ascvd10yrPct"] is not None and a["egfr"] is not None


def test_whatif_lowering_hba1c_reduces_risk():
    base = clinical.project(age=60, sex="M", creatinine=1.0, hba1c=8.0, ldl=160)
    wf = clinical.whatif(base, {"hba1c": 6.5})
    assert wf["delta"]["riskIndex"] <= 0  # HbA1c↓ → 위험지수↓
    assert "disclaimer" in base
