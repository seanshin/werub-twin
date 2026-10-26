"""입원 위험 점수 — Padua(VTE)·KDIGO AKI 병기·AWOL(섬망) 전사 검증(worked examples).

출처: Padua(Barbar 2010)·KDIGO 2012 AKI·AWOL(Douglas 2013).
"""
from twin.risk.inpatient import awol_delirium, kdigo_aki_stage, padua_vte


def test_padua_high_and_low():
    """활동성암+거동제한+≥70 → 7점 고위험(VTE ~11%) / 비만만 → 1점 저위험."""
    p = padua_vte(age=75, active_cancer=True, reduced_mobility=True)
    assert p["score"] == 7 and p["riskBand"] == "high"
    assert p["vteRateNoProphylaxisPct"] == 11.0
    low = padua_vte(age=50, bmi=32)
    assert low["score"] == 1 and low["riskBand"] == "low"


def test_padua_weighted_points():
    """가중치 정합: 활동성암·이전VTE·거동·혈전성향=3 · 외상수술=2 · 나머지=1."""
    p = padua_vte(age=68, active_cancer=True, previous_vte=True, recent_trauma_surgery=True, bmi=31)
    # cancer(3)+prevVTE(3)+trauma(2)+obesity(1) = 9
    assert p["components"]["active_cancer"] == 3 and p["components"]["recent_trauma_surgery"] == 2
    assert p["score"] == 9 and p["riskBand"] == "high"


def test_kdigo_aki_stages():
    """KDIGO 병기: 1.5–1.9배/≥0.3↑=1 · 2–2.9배=2 · ≥3배 또는 ≥4.0=3."""
    assert kdigo_aki_stage(current_cr=1.4, baseline_cr=1.0)["stage"] == 1   # abs 0.4 ≥0.3
    assert kdigo_aki_stage(current_cr=2.4, baseline_cr=1.0)["stage"] == 2
    assert kdigo_aki_stage(current_cr=3.5, baseline_cr=1.0)["stage"] == 3
    assert kdigo_aki_stage(current_cr=4.5, baseline_cr=1.4)["stage"] == 3   # ≥4.0 + 급성


def test_kdigo_aki_chronic_not_flagged():
    """만성 안정 고Cr(급성 상승 없음) → Stage 0(오탐 방지). 값 부재 → None."""
    r = kdigo_aki_stage(current_cr=4.5, baseline_cr=4.3)
    assert r["stage"] == 0 and r["riskBand"] == "none"
    assert kdigo_aki_stage(current_cr=None, baseline_cr=1.0) is None
    assert kdigo_aki_stage(current_cr=2.0, baseline_cr=0) is None


def test_awol_delirium_incidence():
    """AWOL 점수별 섬망 발생률(Douglas 2013): 0→2% · 3→20% 고위험 · 나이 필수."""
    w = awol_delirium(age=82, disoriented=True, illness_severe=True)
    assert w["score"] == 3 and w["riskBand"] == "high" and w["deliriumIncidencePct"] == 20.0
    lo = awol_delirium(age=70)
    assert lo["score"] == 0 and lo["deliriumIncidencePct"] == 2.0 and lo["riskBand"] == "low"
    mid = awol_delirium(age=85, disoriented=True)   # age80(1)+disoriented(1)=2
    assert mid["score"] == 2 and mid["riskBand"] == "intermediate" and mid["deliriumIncidencePct"] == 14.0
    assert awol_delirium(age=None) is None


def test_caprini_weights_and_bands():
    """Caprini 2005 가중 인자·나이 밴드·층화(0–1저/2중/3–4고/≥5최고)."""
    from twin.risk.inpatient import caprini_vte
    # 65세(2)+BMI30(1)+대수술(2)+악성(2)+과거VTE(3)=10 → 최고위험
    r = caprini_vte(age=65, bmi=30, factors=["major_open_surgery", "malignancy", "prior_vte"])
    assert r["score"] == 10 and r["riskBand"] == "highest"
    assert r["agePoints"] == 2 and r["bmiPoints"] == 1 and r["factorPoints"] == 7
    # 나이 밴드
    assert caprini_vte(age=45)["score"] == 1 and caprini_vte(age=45)["riskBand"] == "low"
    assert caprini_vte(age=61)["riskBand"] == "moderate"      # 2
    assert caprini_vte(age=41, factors=["malignancy"])["riskBand"] == "high"  # 3
    # 가족력 VTE = 3점(다출처 정합·MDCalc 추출 오류 정정)
    assert caprini_vte(factors=["family_history_vte"])["score"] == 3
    # 5점 인자 단일 → 최고위험
    assert caprini_vte(factors=["hip_pelvis_leg_fracture"])["riskBand"] == "highest"


def test_caprini_unknown_factor_ignored():
    from twin.risk.inpatient import caprini_vte
    r = caprini_vte(factors=["bogus", "stroke"])
    assert r["score"] == 5 and r["unknownFactors"] == ["bogus"]
