"""PE 중증도 — PESI·sPESI(Aujesky 2005/Jiménez 2010)·2026 AHA/ACC Category A–E. 전사 검증·fail-safe."""
from twin.risk.pe_severity import pe_category, pesi, spesi


def test_pesi_all_components():
    """70세 남·암·심부전·만성폐·HR115·SBP95·RR32·35.5℃·의식변화·SpO2 88 → 300점 V."""
    r = pesi(age=70, male=True, cancer=True, heart_failure=True, chronic_lung=True,
             hr=115, sbp=95, resp_rate=32, temp=35.5, altered_mental=True, spo2=88)
    # 70+10+30+10+10+20+30+20+20+60+20 = 300
    assert r["score"] == 300 and r["pesiClass"] == "V" and r["riskBand"] == "very_high"
    assert r["missingInputs"] == []


def test_pesi_class_boundaries():
    """등급 경계(Aujesky): I ≤65 · II 66–85 · III 86–105 · IV 106–125 · V >125."""
    f = dict(male=False)
    assert pesi(age=65, **f)["pesiClass"] == "I"
    assert pesi(age=66, **f)["pesiClass"] == "II"
    assert pesi(age=85, **f)["pesiClass"] == "II"
    assert pesi(age=86, **f)["pesiClass"] == "III"
    assert pesi(age=76, male=True, cancer=True)["pesiClass"] == "IV"   # 76+10+30=116
    assert pesi(age=66, male=True, altered_mental=True)["pesiClass"] == "V"  # 66+10+60=136


def test_pesi_missing_surfaced_and_failsafe():
    """활력/성별 결측 → 0 처리 + missingInputs 표면화 · 나이 부재 → None."""
    r = pesi(age=50)
    assert set(r["missingInputs"]) == {"HR", "SBP", "호흡수", "체온", "SpO2", "성별"}
    assert r["score"] == 50                          # 나이만
    assert pesi(age=None) is None


def test_spesi_items_and_bands():
    """sPESI(Jiménez): 나이>80·암·만성심폐·HR≥110·SBP<100·SpO2<90 각 1점 · 0=저(1.0%)/≥1=고(10.9%)."""
    lo = spesi(age=80, hr=100, sbp=100, spo2=95)     # 80은 >80 아님 → 0점
    assert lo["score"] == 0 and lo["riskBand"] == "low" and lo["mortality30dPct"] == 1.0
    hi = spesi(age=81, cancer=True, chronic_cardiopulmonary=True, hr=110, sbp=99, spo2=89)
    assert hi["score"] == 6 and hi["riskBand"] == "high" and hi["mortality30dPct"] == 10.9
    assert spesi(age=None) is None
    assert set(spesi(age=50)["missingInputs"]) == {"HR", "SBP", "SpO2"}


def test_category_hemodynamic_tiers():
    """혈역학 상위 우선: E2 불응성 · E1 지속 저혈압 · D2 일과성+관류저하 · D1 일과성."""
    assert pe_category(refractory_shock=True)["label"] == "E2"
    assert pe_category(hypotension_persistent=True)["label"] == "E1"
    assert pe_category(hypotension_transient=True, hypoperfusion=True)["label"] == "D2"
    assert pe_category(hypotension_transient=True)["label"] == "D1"


def test_category_severity_tiers():
    """A 무증상 · B 저중증 · C 고중증(sPESI≥1 또는 PESI III–V)."""
    assert pe_category(symptomatic=False, spesi_score=0)["category"] == "A"
    assert pe_category(spesi_score=0, pesi_class="II")["category"] == "B"
    assert pe_category(spesi_score=1)["category"] == "C"
    assert pe_category(spesi_score=0, pesi_class="III")["category"] == "C"


def test_category_c_subclassification():
    """C1=둘 다 평가·음성 · C2=1개 양성 · C3=둘 다 양성 · 미상 포함 → 서브 미정(과소분류 방지)."""
    assert pe_category(spesi_score=1, troponin_elevated=True, rv_dysfunction=True)["subcategory"] == "C3"
    assert pe_category(spesi_score=1, troponin_elevated=True)["subcategory"] == "C2"
    assert pe_category(spesi_score=1, troponin_elevated=False, rv_dysfunction=False)["subcategory"] == "C1"
    part = pe_category(spesi_score=1, troponin_elevated=False)   # RV 미상 → C1 금지
    assert part["subcategory"] is None and "미평가" in part["note"]


def test_category_failsafe_and_modifier():
    """중증도 점수 미상 → category None(감별 불가 표면화) · 호흡 수식어 R 부가."""
    unk = pe_category(spesi_score=None, pesi_class=None)
    assert unk["category"] is None and "감별 불가" in unk["note"]
    assert pe_category(spesi_score=1, troponin_elevated=True,
                       respiratory_compromise=True)["label"] == "C2R"
