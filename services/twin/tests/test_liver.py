"""간질환 위험 점수 — FIB-4·APRI·MELD-Na·MELD 3.0·Child-Pugh. 권위 출처 worked example 재현·fail-safe."""
from twin.risk.liver import apri, child_pugh, fib4, meld3, meld_na


def test_meld3_worked_examples():
    """MELD 3.0(Kim 2021·성별·알부민·상호작용). 계수 정확 전사 검증."""
    # 여성·bili3.0·INR1.5·Cr1.2·Na130·alb3.0 → 23(성별항+알부민항 반영)
    assert meld3(bilirubin=3.0, inr=1.5, creatinine=1.2, sodium=130, albumin=3.0, female=True)["score"] == 23
    # 남성 동일 → female 항(1.33) 없어 21
    assert meld3(bilirubin=3.0, inr=1.5, creatinine=1.2, sodium=130, albumin=3.0, female=False)["score"] == 21
    # 저값 floor → 6 · 극단 상한 40
    assert meld3(bilirubin=0.5, inr=0.9, creatinine=0.8, sodium=140, albumin=4.0, female=False)["score"] == 6
    assert meld3(bilirubin=50, inr=10, creatinine=5, sodium=120, albumin=1.0, female=True)["score"] == 40


def test_meld3_failsafe():
    # 성별 불명(None) → None(추측 금지)
    assert meld3(bilirubin=3.0, inr=1.5, creatinine=1.2, sodium=130, albumin=3.0, female=None) is None
    assert meld3(bilirubin=None, inr=1.5, creatinine=1.2, sodium=130, albumin=3.0, female=True) is None


def test_child_pugh_classes():
    """Class A(5–6)/B(7–9)/C(10–15) 경계·생존(StatPearls). bili/alb/INR 임계 + 복수·뇌증 등급."""
    # bili1(1)+alb4(1)+INR1(1)+복수none(1)+뇌증none(1)=5 → A
    a = child_pugh(bilirubin=1.0, albumin=4.0, inr=1.0)
    assert a["score"] == 5 and a["childClass"] == "A" and a["survival1yrPct"] == 100
    # 전부 3점 = 15 → C
    c = child_pugh(bilirubin=3.5, albumin=2.5, inr=2.5, ascites="moderate", encephalopathy="grade3-4")
    assert c["score"] == 15 and c["childClass"] == "C" and c["riskBand"] == "high"
    # 9점 = B 경계
    b = child_pugh(bilirubin=2.5, albumin=3.0, inr=1.8, ascites="slight")
    assert b["score"] == 9 and b["childClass"] == "B"


def test_child_pugh_thresholds():
    """임계 경계: bili 2/3 · alb 3.5/2.8 · INR 1.7/2.3."""
    assert child_pugh(bilirubin=1.9, albumin=4.0, inr=1.0)["components"]["bilirubin"] == 1
    assert child_pugh(bilirubin=2.0, albumin=4.0, inr=1.0)["components"]["bilirubin"] == 2
    assert child_pugh(bilirubin=3.1, albumin=4.0, inr=1.0)["components"]["bilirubin"] == 3
    assert child_pugh(bilirubin=1.0, albumin=2.8, inr=1.0)["components"]["albumin"] == 2
    assert child_pugh(bilirubin=1.0, albumin=2.7, inr=1.0)["components"]["albumin"] == 3
    assert child_pugh(bilirubin=1.0, albumin=4.0, inr=2.3)["components"]["inr"] == 2
    assert child_pugh(bilirubin=1.0, albumin=4.0, inr=2.4)["components"]["inr"] == 3


def test_child_pugh_failsafe():
    assert child_pugh(bilirubin=None, albumin=4.0, inr=1.0) is None
    assert child_pugh(bilirubin=1.0, albumin=None, inr=1.0) is None


def test_apri_worked_examples():
    """APRI = (AST/40)/혈소판×100 — 순수 산술. 컷오프 <0.5·0.5–1.5·>1.5(>2.0 간경변)."""
    # AST80·PLT150 → (80/40)/150×100=1.33 미결정
    assert apri(ast=80, platelets=150)["score"] == 1.33
    assert apri(ast=80, platelets=150)["riskBand"] == "intermediate"
    # AST120·PLT100 → 3.0 高(간경변 시사)
    high = apri(ast=120, platelets=100)
    assert high["score"] == 3.0 and high["riskBand"] == "high" and "간경변" in high["note"]
    # AST20·PLT250 → 0.2 低
    assert apri(ast=20, platelets=250)["riskBand"] == "low"


def test_apri_failsafe():
    assert apri(ast=None, platelets=150) is None
    assert apri(ast=80, platelets=0) is None   # 0 나눗셈 방지


def test_meld_na_worked_example():
    """OPTN worked example: 빌리루빈 3.0·INR 1.5·Cr 1.2·Na 130 → MELD base 17 → MELD-Na 22."""
    m = meld_na(bilirubin=3.0, inr=1.5, creatinine=1.2, sodium=130)
    assert m["meldBase"] == 17
    assert m["score"] == 22
    assert m["mortality3moPct"] == 19.6      # 20–29 구간(Wiesner 2003)
    assert m["riskBand"] == "moderate"


def test_meld_na_bounds():
    """경계: 모든 값 <1.0 → floor 1.0 → 최소 6 · Na≤11 미보정 · 투석 Cr 4.0 · 상한 40."""
    assert meld_na(bilirubin=0.5, inr=0.9, creatinine=0.8)["score"] == 6   # 전부 floor
    # 저 MELD(≤11)는 Na 보정 안 함
    low = meld_na(bilirubin=0.5, inr=0.9, creatinine=0.8, sodium=125)
    assert low["score"] == 6 and low["sodiumUsed"] is None
    # 주2회+ 투석 → Cr 4.0 고정
    d = meld_na(bilirubin=2.0, inr=1.3, creatinine=1.1, dialysis_twice_week=True)
    assert d["cappedCr"] is True
    # 극단값 상한 40
    assert meld_na(bilirubin=50, inr=10, creatinine=4, sodium=125)["score"] == 40


def test_meld_na_failsafe():
    assert meld_na(bilirubin=None, inr=1.5, creatinine=1.2) is None
    assert meld_na(bilirubin=3.0, inr=None, creatinine=1.2) is None
    assert meld_na(bilirubin=3.0, inr=1.5, creatinine=None) is None


def test_fib4_worked_examples():
    """FIB-4 = (나이×AST)/(혈소판×√ALT) — 순수 산술 재현."""
    # 60·AST50·ALT30·PLT150 → 3000/(150·5.477)=3.65 高
    high = fib4(age=60, ast=50, alt=30, platelets=150)
    assert high["score"] == 3.65 and high["riskBand"] == "high"
    # 40·AST20·ALT25·PLT250 → 800/1250=0.64 低
    low = fib4(age=40, ast=20, alt=25, platelets=250)
    assert low["score"] == 0.64 and low["riskBand"] == "low"


def test_fib4_age_adjusted_cutoff():
    """≥65세는 저위험 컷오프 2.0(1.3 아님) — 동일 점수가 <65 미결정, ≥65 저위험."""
    # score ≈1.6 만들기: 55·AST30·ALT30·PLT150 → 1650/(150·5.477)=2.01 → 경계
    # 명확히: score 1.5대 → 나이만 바꿔 밴드 전환 확인
    young = fib4(age=50, ast=28, alt=30, platelets=150)   # (50·28)/(150·5.477)=1.70
    old = fib4(age=66, ast=23, alt=30, platelets=150)     # (66·23)/821.6=1.85 <2.0
    assert 1.3 <= young["score"] <= 2.67 and young["riskBand"] == "intermediate"
    assert old["score"] < 2.0 and old["riskBand"] == "low" and old["ageAdjusted"] is True


def test_fib4_failsafe():
    assert fib4(age=None, ast=50, alt=30, platelets=150) is None
    assert fib4(age=60, ast=50, alt=30, platelets=0) is None   # 0 나눗셈 방지
    assert fib4(age=60, ast=50, alt=0, platelets=150) is None   # √0 방지
