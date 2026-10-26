"""폐렴 중증도 CURB-65 — 위험군·사망률·결측 표면화·fail-safe(Lim 2003 / MDCalc)."""
from twin.risk.pneumonia import curb65


def test_curb65_high_all_components():
    """80세·착란·BUN25·RR32·SBP85 → 5점 고위험(사망 22%·ICU 고려)."""
    r = curb65(age=80, confusion=True, bun=25, resp_rate=32, sbp=85)
    assert r["score"] == 5 and r["riskBand"] == "high"
    assert r["mortality30dPct"] == 22.0
    assert r["components"]["urea"] == 1 and r["components"]["blood_pressure"] == 1


def test_curb65_bands():
    """위험군 경계: 0–1 저(1.5%) · 2 중(9.2%) · ≥3 고(22%)."""
    assert curb65(age=50)["riskBand"] == "low"          # 0점
    assert curb65(age=70)["score"] == 1                  # 나이만 1점 저위험
    assert curb65(age=66, bun=20)["riskBand"] == "moderate"   # 2점
    assert curb65(age=66, bun=20)["mortality30dPct"] == 9.2
    assert curb65(age=80, confusion=True, resp_rate=30)["riskBand"] == "high"  # 3점


def test_curb65_urea_and_bp_logic():
    """요소: urea_high 오버라이드 > BUN>19 · 혈압: SBP<90 또는 DBP≤60."""
    assert curb65(age=40, bun=19)["components"]["urea"] == 0       # 경계(>19 아님)
    assert curb65(age=40, bun=19.5)["components"]["urea"] == 1
    assert curb65(age=40, urea_high=True)["components"]["urea"] == 1  # mmol/L 케이스 오버라이드
    assert curb65(age=40, dbp=60)["components"]["blood_pressure"] == 1   # ≤60
    assert curb65(age=40, sbp=90)["components"]["blood_pressure"] == 0   # <90 아님


def test_curb65_missing_inputs_surfaced():
    """활력/BUN 결측 → 0 처리하되 missingInputs로 과소평가 가능 표면화."""
    r = curb65(age=70)
    assert set(r["missingInputs"]) == {"요소(BUN)", "호흡수", "혈압"}
    # 전부 제공되면 missing 없음
    assert curb65(age=70, bun=10, resp_rate=18, sbp=120)["missingInputs"] == []


def test_curb65_failsafe():
    assert curb65(age=None) is None
