"""검증된 심혈관 위험엔진 — ASCVD Pooled Cohort Equations (2013 ACC/AHA).

출처: Goff DC et al., Circulation 2014;129(25 Suppl 2):S49 — White/Other 계수.
10년 동맥경화성 심혈관(ASCVD) 위험(%). 유효연령 40~79세.
★ 참고용 위험지수 대체 — 공개 계수 구현(plan §7.1 P5-1).
"""
from __future__ import annotations

import math

from ._util import clamp_pct
from .sex_util import normalize_sex

# White/Other 계수 (남=AA 별도식 미구현 → 보수적으로 White/Other 적용)
_COEF = {
    "F": {"ln_age": -29.799, "ln_age2": 4.884, "ln_tc": 13.540, "ln_age_tc": -3.114,
          "ln_hdl": -13.578, "ln_age_hdl": 3.149, "ln_sbp_t": 2.019, "ln_sbp_u": 1.957,
          "smoker": 7.574, "ln_age_smoker": -1.665, "dm": 0.661, "S0": 0.9665, "mean": -29.18},
    "M": {"ln_age": 12.344, "ln_age2": 0.0, "ln_tc": 11.853, "ln_age_tc": -2.664,
          "ln_hdl": -7.990, "ln_age_hdl": 1.769, "ln_sbp_t": 1.797, "ln_sbp_u": 1.764,
          "smoker": 7.837, "ln_age_smoker": -1.795, "dm": 0.658, "S0": 0.9144, "mean": 61.18},
}


def ascvd_pce_10yr(*, age, sex, total_chol, hdl, sbp, treated_bp=False,
                   smoker=False, diabetes=False) -> float | None:
    """10년 ASCVD 위험(%). total_chol/hdl: mg/dL, sbp: mmHg. 유효 40~79세(범위 클램프)."""
    if not (age and total_chol and hdl and sbp):
        return None
    if total_chol <= 0 or hdl <= 0 or sbp <= 0:  # log 정의역 보호(오염 검사값 → 미산출·500 방지)
        return None
    sex_key = normalize_sex(sex)
    if sex_key is None:             # 성별 불명 → 성별특이식 산출 금지(침묵 남성 폴백 방지)
        return None
    age = float(age)
    if age < 40 or age > 79:        # ASCVD PCE 검증 연령(40~79) 밖 → 미산출(클램프 금지)
        return None
    c = _COEF[sex_key]
    la, ltc, lhdl, lsbp = math.log(age), math.log(total_chol), math.log(hdl), math.log(sbp)
    s = (c["ln_age"] * la + c["ln_age2"] * la * la + c["ln_tc"] * ltc + c["ln_age_tc"] * la * ltc
         + c["ln_hdl"] * lhdl + c["ln_age_hdl"] * la * lhdl
         + (c["ln_sbp_t"] if treated_bp else c["ln_sbp_u"]) * lsbp
         + c["smoker"] * (1 if smoker else 0) + c["ln_age_smoker"] * la * (1 if smoker else 0)
         + c["dm"] * (1 if diabetes else 0))
    risk = 1 - c["S0"] ** math.exp(s - c["mean"])
    return clamp_pct(risk)


def ukpds56_chd_10yr(*, age, sex, hba1c, sbp, total_chol, hdl,
                     smoker=False, afro_caribbean=False, years=10,
                     dm_duration_years=None) -> float | None:
    """UKPDS 56 관상동맥(CHD) 10년 위험(%) — 당뇨 특이. Stevens, Clin Sci 2001 공개 방정식.
    total_chol/hdl: 동일 단위(비율 사용). 검증식(ASCVD 보완 — 당뇨 특이).

    원식의 연령 항은 **진단 시점 연령**이고 연간 위험은 유병기간에 따라 d=1.078배씩 증가한다.
    `dm_duration_years` 제공 시 진단연령(age−T)·기존 유병기간 배수(d^T)를 반영. **미제공(None) 시
    신규진단(T=0) 가정 = 장기 유병 환자에서 과소추정 방향**(HIS에 진단시점 부재 — 데이터 게이트)."""
    if not (age and hba1c and sbp and total_chol and hdl):
        return None
    if hba1c <= 0 or sbp <= 0 or total_chol <= 0 or hdl <= 0:  # 정의역 보호(거듭제곱·log·비율)
        return None
    if not (40 <= float(age) <= 90):  # UKPDS 성인 T2DM 모델 — 소아/청년·초고령 외삽 거부
        return None
    sex_key = normalize_sex(sex)
    if sex_key is None:             # 성별 불명 → 산출 보류
        return None
    dur = float(dm_duration_years) if dm_duration_years is not None else 0.0
    if dur < 0 or dur > float(age):
        return None                 # 비정상 유병기간(데이터 오류) → 미산출
    age_dx = float(age) - dur       # 진단 시점 연령(원식 AGE)
    female = 1 if sex_key == "F" else 0
    ratio = total_chol / hdl
    d = 1.078
    q = (0.0112 * 1.059 ** (age_dx - 55) * 0.525 ** female * 0.390 ** (1 if afro_caribbean else 0)
         * 1.350 ** (1 if smoker else 0) * 1.183 ** (hba1c - 6.72)
         * 1.088 ** ((sbp - 135.7) / 10) * 3.845 ** (math.log(ratio) - 1.59))
    q *= d ** dur                   # 기존 유병기간만큼 상승한 현재 연간 위험
    risk = 1 - math.exp(-q * (1 - d ** years) / (1 - d))
    return clamp_pct(risk)


def ascvd_category(pct: float | None) -> str | None:
    if pct is None:
        return None
    if pct >= 20:
        return "high"
    if pct >= 7.5:
        return "intermediate"
    if pct >= 5:
        return "borderline"
    return "low"
