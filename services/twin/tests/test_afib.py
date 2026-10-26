"""심방세동 항응고 결정지원 — CHA₂DS₂-VASc·HAS-BLED 전사 검증(worked examples).

출처: CHA₂DS₂-VASc(Lip 2010)·연간위험 Friberg 2012·ESC 2020 권고 / HAS-BLED(Pisters 2010).
"""
from twin.risk.afib import cha2ds2_vasc, has_bled


def test_cvasc_worked_example_high():
    """75F·HTN·DM → 5점(age≥75+2, 여성+1, HTN+1, DM+1), Friberg 7.2%, 항응고 권장."""
    r = cha2ds2_vasc(age=75, sex="F", hypertension=True, diabetes=True)
    assert r["score"] == 5
    assert r["annualStrokePct"] == 7.2          # Friberg 2012
    assert r["riskBand"] == "high"


def test_cvasc_low_and_sex_gate():
    """60M 무위험 → 0점 저위험 / 50F 성별점만 → 1점 저위험(순 성별) / 성별불명 → None."""
    assert cha2ds2_vasc(age=60, sex="M")["score"] == 0
    assert cha2ds2_vasc(age=60, sex="M")["riskBand"] == "low"
    f = cha2ds2_vasc(age=50, sex="F")
    assert f["score"] == 1 and f["riskBand"] == "low"   # 순 성별 위험 → 항응고 불필요
    assert cha2ds2_vasc(age=70, sex="U") is None         # 성별불명 → 산출 차단(추측 금지)
    assert cha2ds2_vasc(age=None, sex="M") is None


def test_cvasc_intermediate_nonsex_one():
    """비성별 위험인자 1개(66M, 65-74 연령만) → 중등도 · 항응고 고려(ESC 2020 Class IIa)."""
    r = cha2ds2_vasc(age=66, sex="M")
    assert r["score"] == 1 and r["riskBand"] == "intermediate"
    assert "고려" in r["recommendation"]
    # 여성 성별점이 더해져도 비성별 인자=1이면 여전히 중등도(성별점은 권고 기준 제외)
    rf = cha2ds2_vasc(age=66, sex="F")
    assert rf["score"] == 2 and rf["riskBand"] == "intermediate"


def test_cvasc_stroke_prior_doubles():
    """뇌졸중력 +2 · 65-74 +1 · 혈관질환 +1 — 가점 정합."""
    r = cha2ds2_vasc(age=70, sex="M", hypertension=True, prior_stroke=True, vascular_disease=True)
    # age65-74(1)+HTN(1)+stroke(2)+vascular(1) = 5
    assert r["score"] == 5 and r["components"]["stroke_tia"] == 2
    assert r["riskBand"] == "high"


def test_cvasc_full_stroke_table():
    """Friberg 2012 연간 뇌졸중률 표 정합(0~9)."""
    assert cha2ds2_vasc(age=60, sex="M")["annualStrokePct"] == 0.2
    # 점수 9 = 모든 인자(여성·고령·전조건)
    r9 = cha2ds2_vasc(age=80, sex="F", chf=True, hypertension=True, diabetes=True,
                      prior_stroke=True, vascular_disease=True)
    assert r9["score"] == 9 and r9["annualStrokePct"] == 12.2


def test_has_bled_high_and_low():
    """70·조절안된HTN·뇌졸중·출혈력 → 4점 고위험(≥3) / 55·HTN → 1점 저위험 / 나이필수."""
    h = has_bled(age=70, hypertension_uncontrolled=True, prior_stroke=True, bleeding_history=True)
    assert h["score"] == 4 and h["riskBand"] == "high"
    assert has_bled(age=55, hypertension_uncontrolled=True)["score"] == 1
    assert has_bled(age=55, hypertension_uncontrolled=True)["riskBand"] == "low"
    assert has_bled(age=None) is None
