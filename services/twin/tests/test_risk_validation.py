"""임상 위험엔진 검증 하니스 — 공인식 정확도·임상 불변식.

검증 대상은 *공개·검증된* 방정식이므로 신뢰성 = (1) 문헌/계산기 참조값 재현,
(2) 임상 불변식(단조성·경계·적용범위) 준수. 의료 출력의 신뢰도 backbone.

참조 출처:
- ASCVD: Goff DC et al., Circulation 2014 (ACC/AHA Pooled Cohort Equations). White/Other 계수.
- CKD-EPI 2021: Inker LA et al., NEJM 2021 (race-free).
- UKPDS 56 CHD: Stevens RJ et al., Clin Sci 2001.
"""
from twin.risk.clinical import ckd_stage, egfr_ckd_epi_2021, project
from twin.risk.clinical_pce import ascvd_category, ascvd_pce_10yr, ukpds56_chd_10yr

# ── 부동소수 비교 허용오차 ──
TOL = 0.15  # 반올림(소수1자리)·계수 정밀도 고려한 절대 %p 허용


# ─────────────────────────────────────────────────────────────
# 1. 참조 벡터 — 외부 앵커 + 골든 회귀
# ─────────────────────────────────────────────────────────────
def test_ascvd_canonical_acc_aha_reference():
    """ACC/AHA 2013 교과서 표준 예제: 55세 백인 여성, TC213·HDL50·SBP120(미치료)·
    비흡연·비당뇨 → 2.1% (공식 위험계산기 문서값). 구현이 이를 재현해야 함."""
    r = ascvd_pce_10yr(age=55, sex="F", total_chol=213, hdl=50, sbp=120)
    assert abs(r - 2.1) <= TOL, f"canonical 55F 기대 2.1%, 실제 {r}"


def test_ascvd_golden_regression():
    """골든 회귀 — 계수/로직 변경 감지(현재 검증된 출력 고정)."""
    assert abs(ascvd_pce_10yr(age=55, sex="M", total_chol=213, hdl=50, sbp=120) - 5.4) <= TOL
    assert abs(ascvd_pce_10yr(age=79, sex="M", total_chol=200, hdl=45, sbp=130) - 32.5) <= TOL
    assert abs(ascvd_pce_10yr(age=40, sex="F", total_chol=180, hdl=60, sbp=110) - 0.3) <= TOL


def test_egfr_ckd_epi_2021_reference():
    """CKD-EPI 2021 race-free — 공개 계산기(MDCalc/NKF) 대조 앵커."""
    assert abs(egfr_ckd_epi_2021(creatinine_mg_dl=1.0, age=60, sex="M") - 86.2) <= 1.0
    assert abs(egfr_ckd_epi_2021(creatinine_mg_dl=1.0, age=60, sex="F") - 64.5) <= 1.0
    # 정상 신기능 청년 남성
    assert egfr_ckd_epi_2021(creatinine_mg_dl=0.8, age=40, sex="M") > 100


def test_ukpds_golden_regression():
    assert abs(ukpds56_chd_10yr(age=55, sex="M", hba1c=7, sbp=140, total_chol=200, hdl=40) - 16.4) <= TOL


# ─────────────────────────────────────────────────────────────
# 2. 임상 불변식 — 단조성(위험인자↑ → 위험↑). 안전성 속성.
# ─────────────────────────────────────────────────────────────
def _ascvd(**kw):
    base = dict(age=55, sex="M", total_chol=200, hdl=50, sbp=120)
    return ascvd_pce_10yr(**{**base, **kw})


def test_ascvd_monotonic_increasing_risk_factors():
    b = _ascvd()
    assert _ascvd(age=65) > b          # 고령 ↑
    assert _ascvd(sbp=160) > b         # 고혈압 ↑
    assert _ascvd(total_chol=280) > b  # 고콜레스테롤 ↑
    assert _ascvd(smoker=True) > b     # 흡연 ↑
    assert _ascvd(diabetes=True) > b   # 당뇨 ↑
    assert _ascvd(treated_bp=True) > b  # 치료 중 = 기저 위험 더 높음 ↑


def test_ascvd_hdl_protective():
    """HDL(좋은 콜레스테롤) ↑ → 위험 ↓."""
    assert _ascvd(hdl=70) < _ascvd(hdl=40)


def test_ukpds_monotonic():
    def u(**kw):
        base = dict(age=55, sex="M", hba1c=7, sbp=140, total_chol=200, hdl=40)
        return ukpds56_chd_10yr(**{**base, **kw})
    b = u()
    assert u(hba1c=9) > b          # 혈당조절 악화 ↑
    assert u(sbp=170) > b          # 고혈압 ↑
    assert u(age=65) > b           # 고령 ↑
    assert u(smoker=True) > b      # 흡연 ↑
    assert u(total_chol=260) > b   # TC/HDL 비율 ↑ → ↑


def test_egfr_monotonic():
    """eGFR: 크레아티닌↑ → eGFR↓, 고령 → eGFR↓, 여성 보정."""
    assert egfr_ckd_epi_2021(creatinine_mg_dl=2.0, age=60, sex="M") < \
        egfr_ckd_epi_2021(creatinine_mg_dl=1.0, age=60, sex="M")
    assert egfr_ckd_epi_2021(creatinine_mg_dl=1.0, age=80, sex="M") < \
        egfr_ckd_epi_2021(creatinine_mg_dl=1.0, age=50, sex="M")
    assert egfr_ckd_epi_2021(creatinine_mg_dl=1.0, age=60, sex="F") < \
        egfr_ckd_epi_2021(creatinine_mg_dl=1.0, age=60, sex="M")


# ─────────────────────────────────────────────────────────────
# 3. 경계·적용범위·출력 도메인 — 잘못된 외삽 방지
# ─────────────────────────────────────────────────────────────
def test_ascvd_age_domain():
    """PCE 검증 연령 40~79세 밖 → None(외삽 금지, 클램프 안 함)."""
    assert ascvd_pce_10yr(age=39, sex="M", total_chol=200, hdl=45, sbp=130) is None
    assert ascvd_pce_10yr(age=80, sex="M", total_chol=200, hdl=45, sbp=130) is None
    assert ascvd_pce_10yr(age=40, sex="M", total_chol=200, hdl=45, sbp=130) is not None
    assert ascvd_pce_10yr(age=79, sex="M", total_chol=200, hdl=45, sbp=130) is not None


def test_ascvd_missing_inputs_returns_none():
    assert ascvd_pce_10yr(age=55, sex="M", total_chol=None, hdl=50, sbp=120) is None
    assert ascvd_pce_10yr(age=None, sex="M", total_chol=200, hdl=50, sbp=120) is None


def test_ascvd_output_bounded():
    """위험은 0~100% 범위. 극단 입력도 경계 내."""
    extreme = ascvd_pce_10yr(age=79, sex="M", total_chol=320, hdl=20, sbp=200,
                             treated_bp=True, smoker=True, diabetes=True)
    assert 0.0 <= extreme <= 100.0


def test_ukpds_adult_only():
    assert ukpds56_chd_10yr(age=39, sex="M", hba1c=7, sbp=140, total_chol=200, hdl=40) is None


def test_egfr_domain():
    """성인(≥18)·양수 크레아티닌만. 그 밖은 None."""
    assert egfr_ckd_epi_2021(creatinine_mg_dl=1.0, age=17, sex="M") is None
    assert egfr_ckd_epi_2021(creatinine_mg_dl=0, age=50, sex="M") is None
    assert egfr_ckd_epi_2021(creatinine_mg_dl=-1, age=50, sex="M") is None


def test_ckd_stage_thresholds():
    """KDIGO 병기 경계 정확."""
    assert ckd_stage(95) == "G1"
    assert ckd_stage(90) == "G1" and ckd_stage(89.9) == "G2"
    assert ckd_stage(60) == "G2" and ckd_stage(59.9) == "G3a"
    assert ckd_stage(45) == "G3a" and ckd_stage(44.9) == "G3b"
    assert ckd_stage(30) == "G3b" and ckd_stage(29.9) == "G4"
    assert ckd_stage(15) == "G4" and ckd_stage(14.9) == "G5"
    assert ckd_stage(None) is None


def test_ascvd_category_thresholds():
    """ACC/AHA 위험 범주 경계(20/7.5/5)."""
    assert ascvd_category(25) == "high" and ascvd_category(20) == "high"
    assert ascvd_category(19.9) == "intermediate" and ascvd_category(7.5) == "intermediate"
    assert ascvd_category(7.4) == "borderline" and ascvd_category(5) == "borderline"
    assert ascvd_category(4.9) == "low" and ascvd_category(0.1) == "low"
    assert ascvd_category(None) is None


# ─────────────────────────────────────────────────────────────
# 4. project() 통합 — wiring·게이팅 정합
# ─────────────────────────────────────────────────────────────
def test_project_diabetes_gates_ukpds():
    """UKPDS(당뇨 특이)는 diabetes=True에서만 산출."""
    dm = project(age=60, sex="M", creatinine=1.1, hba1c=7.5, sbp=140, ldl=130,
                 hdl=40, total_chol=210, smoker=False, diabetes=True)
    nondm = project(age=60, sex="M", creatinine=1.1, hba1c=5.5, sbp=140, ldl=130,
                    hdl=40, total_chol=210, smoker=False, diabetes=False)
    assert dm["ukpdsChd10yrPct"] is not None
    assert nondm["ukpdsChd10yrPct"] is None
    assert dm["ascvd10yrPct"] is not None and dm["egfr"] is not None


def test_project_sbp_assumed_flag():
    """SBP 미제공 시 가정(120) 사용 + 플래그로 정직 표기."""
    r = project(age=55, sex="M", creatinine=1.0, hba1c=6.0, sbp=None, ldl=120,
                hdl=50, total_chol=200, diabetes=False)
    assert r["ascvdSbpAssumed"] is True


def test_project_pediatric_excludes_adult_engines():
    """소아는 성인 위험엔진(ASCVD/UKPDS) 미산출 + pediatric 플래그."""
    r = project(age=10, sex="M", creatinine=0.5, hba1c=5.4, sbp=100, ldl=90,
                hdl=55, total_chol=160)
    assert r["pediatric"] is True
    assert r["ascvd10yrPct"] is None
