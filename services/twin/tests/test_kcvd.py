"""K-CVD 현지화 — 검증된 한국인 ASCVD 위험엔진(계수 전사·활성).

계수 출처 PMC10593588 Table 2 + Supplementary 3(worked example) 교차검증.
참조벡터(원논문 worked example)로 전사 정확성을 자동 수용 — PREVENT와 동일 패턴.
"""
import pytest

import twin.risk.clinical_kcvd as kcvd
from twin.risk.clinical import project
from twin.risk.clinical_kcvd import (
    coefficients_available,
    kcvd_ascvd_10yr,
    microalbumin_to_kcvd_dipstick,
)


# ─────────────────────────────────────────────────────────────
# 1. 활성 상태 — 계수 전사·검증 완료
# ─────────────────────────────────────────────────────────────
def test_kcvd_active():
    assert coefficients_available() is True


# ─────────────────────────────────────────────────────────────
# 2. 참조벡터(원논문 Supplementary 3 worked example) — 전사 정확성 자동 수용 게이트
#    50세·SBP130·TC180·HDL35·TG160·음성뇨(서수1)·당뇨·흡연·미치료 → 남 2.51%·여 1.48%
# ─────────────────────────────────────────────────────────────
def test_kcvd_worked_example_man():
    r = kcvd_ascvd_10yr(age=50, sex="M", total_chol=180, hdl=35, sbp=130,
                        triglycerides=160, urine_protein=1, smoker=True,
                        diabetes=True, treated_bp=False, treated_lipid=False)
    assert r == pytest.approx(2.51, abs=0.02)


def test_kcvd_worked_example_woman():
    r = kcvd_ascvd_10yr(age=50, sex="F", total_chol=180, hdl=35, sbp=130,
                        triglycerides=160, urine_protein=1, smoker=True,
                        diabetes=True, treated_bp=False, treated_lipid=False)
    assert r == pytest.approx(1.48, abs=0.02)


# ─────────────────────────────────────────────────────────────
# 3. Fail-safe / 2차 게이트 — defense-in-depth 유지
# ─────────────────────────────────────────────────────────────
def test_kcvd_second_gate_verification_off(monkeypatch):
    """계수가 있어도 _COEF_VERIFIED=False면 비활성(추측/오전사 차단)."""
    monkeypatch.setattr(kcvd, "_COEF_VERIFIED", False)
    assert coefficients_available() is False
    assert kcvd_ascvd_10yr(age=60, sex="M", total_chol=200, hdl=45, sbp=140) is None


def test_kcvd_fail_safe_empty_coefficients(monkeypatch):
    """계수 테이블 비면 산출 차단."""
    monkeypatch.setattr(kcvd, "_KCVD_COEF", {})
    assert coefficients_available() is False
    assert kcvd_ascvd_10yr(age=60, sex="M", total_chol=200, hdl=45, sbp=140) is None


def test_kcvd_invalid_inputs_return_none():
    assert kcvd_ascvd_10yr(age=None, sex="M", total_chol=200, hdl=45, sbp=140) is None
    assert kcvd_ascvd_10yr(age=60, sex="M", total_chol=0, hdl=45, sbp=140) is None   # ln 정의역
    assert kcvd_ascvd_10yr(age=60, sex="M", total_chol=200, hdl=0, sbp=140) is None


# ─────────────────────────────────────────────────────────────
# 4. 단조성 불변식 (실 계수) — 위험인자↑→위험↑, HDL 보호
# ─────────────────────────────────────────────────────────────
def test_kcvd_monotonic_real_coefficients():
    def k(**kw):
        base = dict(age=55, sex="M", total_chol=200, hdl=50, sbp=130)
        return kcvd_ascvd_10yr(**{**base, **kw})
    b = k()
    assert k(age=70) > b                  # 고령 ↑
    assert k(sbp=170) > b                 # 고혈압 ↑
    assert k(smoker=True) > b             # 흡연 ↑
    assert k(diabetes=True) > b           # 당뇨 ↑
    assert k(total_chol=280) > b          # 총콜레스테롤 ↑(ln β>0)
    assert k(hdl=70) < k(hdl=40)          # HDL 보호(β<0)
    assert k(urine_protein=4) > k(urine_protein=1)  # 요단백 ↑


def test_kcvd_male_triglyceride_effect():
    """남성식은 TG 포함 — TG↑→위험↑."""
    low = kcvd_ascvd_10yr(age=55, sex="M", total_chol=200, hdl=50, sbp=130, triglycerides=100)
    high = kcvd_ascvd_10yr(age=55, sex="M", total_chol=200, hdl=50, sbp=130, triglycerides=400)
    assert high > low


def test_kcvd_female_excludes_triglyceride():
    """여성식은 TG 미포함 — TG 전달해도 무영향(원논문 정의)."""
    f1 = kcvd_ascvd_10yr(age=55, sex="F", total_chol=200, hdl=50, sbp=130, triglycerides=100)
    f2 = kcvd_ascvd_10yr(age=55, sex="F", total_chol=200, hdl=50, sbp=130, triglycerides=400)
    assert f1 is not None and f1 == f2


def test_kcvd_female_lipid_med_interaction():
    """여성식 지질약 + TC×지질약 상호작용 항 — 산출 영향(0 아님)."""
    no_med = kcvd_ascvd_10yr(age=55, sex="F", total_chol=200, hdl=50, sbp=130, treated_lipid=False)
    on_med = kcvd_ascvd_10yr(age=55, sex="F", total_chol=200, hdl=50, sbp=130, treated_lipid=True)
    assert no_med is not None and on_med is not None and no_med != on_med


def test_kcvd_bp_med_interaction():
    """SBP×HTN약 상호작용 — 치료 상태가 SBP 기여를 조정."""
    untreated = kcvd_ascvd_10yr(age=55, sex="M", total_chol=200, hdl=50, sbp=160, treated_bp=False)
    treated = kcvd_ascvd_10yr(age=55, sex="M", total_chol=200, hdl=50, sbp=160, treated_bp=True)
    assert untreated is not None and treated is not None and untreated != treated


# ─────────────────────────────────────────────────────────────
# 5. 요단백 매핑
# ─────────────────────────────────────────────────────────────
def test_microalbumin_kdigo_mapping():
    """KDIGO 범주(A1/A2/A3) — 정본은 clinical.albuminuria_stage(중복이던 kcvd 함수는 제거·2026-09-03)."""
    from twin.risk.clinical import albuminuria_stage
    assert albuminuria_stage(10) == "A1"
    assert albuminuria_stage(85) == "A2"               # 실측 d00001 A2
    assert albuminuria_stage(300.1) == "A3"
    assert albuminuria_stage(None) is None
    assert albuminuria_stage(-1) is None


def test_microalbumin_kcvd_dipstick_mapping():
    """K-CVD 딥스틱 서수(1~6) 근사 매핑."""
    assert microalbumin_to_kcvd_dipstick(10) == 1      # 음성
    assert microalbumin_to_kcvd_dipstick(85) == 2      # trace (실측 d00001 A2)
    assert microalbumin_to_kcvd_dipstick(300) == 2     # A2 상한
    assert microalbumin_to_kcvd_dipstick(500) == 3     # 1+ (A3)
    assert microalbumin_to_kcvd_dipstick(2000) == 4    # 2+
    assert microalbumin_to_kcvd_dipstick(5000) == 5    # 3+
    assert microalbumin_to_kcvd_dipstick(None) is None
    assert microalbumin_to_kcvd_dipstick(-1) is None


def test_kcvd_urine_protein_default_neutral():
    """요단백 미지정 = 중심값(서수3=1+) 중립 가정 — 음성(1) 입력보다 위험 높음."""
    neutral = kcvd_ascvd_10yr(age=55, sex="M", total_chol=200, hdl=50, sbp=130)
    negative = kcvd_ascvd_10yr(age=55, sex="M", total_chol=200, hdl=50, sbp=130, urine_protein=1)
    assert neutral > negative


# ─────────────────────────────────────────────────────────────
# 6. PCE 인구적합성 caution (즉시·무의존, 유지)
# ─────────────────────────────────────────────────────────────
def test_pce_korean_caution_present_when_ascvd():
    r = project(age=55, sex="M", creatinine=1.0, sbp=130, hdl=50, total_chol=200)
    assert r["ascvd10yrPct"] is not None
    assert r["ascvdCaution"] and "한국" in r["ascvdCaution"]
    assert "K-CVD" in r["disclaimer"]


def test_pce_caution_absent_when_no_ascvd():
    r = project(age=10, sex="M", creatinine=0.5, sbp=100, hdl=55, total_chol=160)
    assert r["ascvd10yrPct"] is None and r["ascvdCaution"] is None


# ─────────────────────────────────────────────────────────────
# 7. project() 결선 — K-CVD 활성·우선
# ─────────────────────────────────────────────────────────────
def test_kcvd_wires_into_project():
    r = project(age=60, sex="M", creatinine=1.0, sbp=140, hdl=45, total_chol=200)
    assert r["kcvdAvailable"] is True
    assert r["kcvdAscvd10yrPct"] is not None
    assert r["preferredAscvdModel"] == "K-CVD"   # 한국모델 우선


def test_kcvd_project_passes_tg_and_urine():
    """project()가 TG·요단백을 K-CVD에 전달 — 산출 영향."""
    base = project(age=60, sex="M", creatinine=1.0, sbp=140, hdl=45, total_chol=200)
    enriched = project(age=60, sex="M", creatinine=1.0, sbp=140, hdl=45, total_chol=200,
                       triglycerides=400, urine_protein=4)
    assert base["kcvdAscvd10yrPct"] != enriched["kcvdAscvd10yrPct"]


def test_kcvd_not_applicable_pediatric():
    """소아 — PCE 미산출이라 K-CVD도 None(병기 게이트)."""
    r = project(age=10, sex="M", creatinine=0.5, sbp=100, hdl=55, total_chol=160)
    assert r["kcvdAscvd10yrPct"] is None


# ─────────────────────────────────────────────────────────────
# 8. 안전 가드 (검토 보완 — C1·H3·M1)
# ─────────────────────────────────────────────────────────────
def test_kcvd_age_gate_rejects_extrapolation():
    """C1: K-CVD 자체 연령 외삽 거부(PCE 게이트에 의존 안 함)."""
    assert kcvd_ascvd_10yr(age=90, sex="M", total_chol=180, hdl=35, sbp=130) is None
    assert kcvd_ascvd_10yr(age=39, sex="M", total_chol=180, hdl=35, sbp=130) is None
    assert kcvd_ascvd_10yr(age=55, sex="M", total_chol=180, hdl=35, sbp=130) is not None


def test_kcvd_unknown_sex_returns_none():
    """H3: 성별 불명(U/None/빈)은 침묵 남성 폴백 금지 → None."""
    for s in ("U", "O", "", None, "unknown"):
        assert kcvd_ascvd_10yr(age=55, sex=s, total_chol=200, hdl=50, sbp=130) is None


def test_kcvd_physiologic_sbp_gate():
    """M1: 생리 범위 밖 SBP = 데이터 오류 → 미산출(clamp로 둔갑 방지)."""
    assert kcvd_ascvd_10yr(age=55, sex="M", total_chol=200, hdl=50, sbp=-10) is None
    assert kcvd_ascvd_10yr(age=55, sex="M", total_chol=200, hdl=50, sbp=300) is None


def test_kcvd_interaction_direction_bp_med():
    """SBP×HTN약 상호작용 부호: 동일 고SBP에서 치료군이 비치료군보다 위험 낮음(β<0)."""
    untreated = kcvd_ascvd_10yr(age=60, sex="M", total_chol=200, hdl=50, sbp=170, treated_bp=False)
    treated = kcvd_ascvd_10yr(age=60, sex="M", total_chol=200, hdl=50, sbp=170, treated_bp=True)
    # htn_med β>0이나 sbp_htnmed β<0 — 고SBP에서 순효과는 치료군 기울기 완화. 방향 회귀 가드.
    assert treated < untreated


def test_microalbumin_kcvd_dipstick_exact_boundaries():
    """경계값 정확성(<= 경계): 1000=1+(3), 3000=2+(4)."""
    assert microalbumin_to_kcvd_dipstick(1000) == 3
    assert microalbumin_to_kcvd_dipstick(1000.1) == 4
    assert microalbumin_to_kcvd_dipstick(3000) == 4
    assert microalbumin_to_kcvd_dipstick(3000.1) == 5


def test_project_exposes_kcvd_assumed_inputs_and_preferred_note():
    """C2·C3: 입력 가정 플래그 + preferred 검증수준 caveat 노출."""
    r = project(age=60, sex="M", creatinine=1.0, sbp=140, hdl=45, total_chol=200)
    assert "urineProtein" in r["kcvdInputsAssumed"]
    assert "triglycerides" in r["kcvdInputsAssumed"]   # 남성·TG 결측
    assert r["preferredModelNote"] and "진행중" in r["preferredModelNote"]
    # TG 제공 시 가정 목록에서 제외
    r2 = project(age=60, sex="M", creatinine=1.0, sbp=140, hdl=45, total_chol=200,
                 triglycerides=150, urine_protein=1)
    assert r2["kcvdInputsAssumed"] == []


def test_project_unknown_sex_no_ascvd_models():
    """H3 end-to-end: 성별 불명이면 ASCVD 계열(PCE·PREVENT·K-CVD) 전부 None."""
    r = project(age=60, sex="U", creatinine=1.0, sbp=140, hdl=45, total_chol=200, hba1c=6.0)
    assert r["ascvd10yrPct"] is None
    assert r["kcvdAscvd10yrPct"] is None
    assert r["preventAscvd10yrPct"] is None
