"""SCORE2 Asia-Pacific (2025) — 10년 치명+비치명 CVD 위험엔진 (범아시아 재보정).

SCORE2(2021)를 아시아·태평양 재보정. **한국 NHIS 포함**(Singapore·China·Brunei·Thailand
와 region 배수 산출). 연령 40–69. 다모델 패널에 한국+범아시아 교차검증 추가.
근거: reference-survey-2026-06-21.md · [Eur Heart J 2025;46(8):702].

★ 활성(2026-07-06): 양성 β·S0·한국 region 스케일 전사·검증 완료.
   출처: ① 성별 β·S0(10) = SCORE2(2021) 유럽계수(양성 동일) — CRAN RiskScorescvd
          `16_SCORE2-Asia-Pacific_func.R`(machine-readable, doi 10.1093/eurheartj/ehab309).
         ② 한국 Low region scale1/scale2 = SCORE2-AP(2025) supplement Table 5(양성별).
         ③ worked example(전사 정확성 게이트) = 50M·Low·흡연·비당뇨·SBP140·TC5.5·HDL1.3 → 10.3%
            (AP 논문/R패키지 예제, 정확 재현 — test_score2ap 회귀벡터).
   대상 인구 = 비당뇨 스크리닝(당뇨는 SCORE2-Diabetes 별도) → diabetes=True면 None(모델 의도).
   계수 날조 절대 금지 원칙 유지 — 전 계수 검증 출처 대응.

알고리즘(공개 구조 — 값 아님):
   변환  cage=(age-60)/5, csbp=(sbp-120)/20, ctchol=(tc_mmol-6), chdl=(hdl_mmol-1.3)/0.5
   LP    = Σ β·(변환변수 + 연령 교호항[cage×smoking·csbp·ctchol·chdl])
   uncal = 1 − S0^exp(LP)
   calib = 1 − exp(−exp(scale1 + scale2·ln(−ln(1−uncal))))   # region 2단계 보정
"""
from __future__ import annotations

import math

from ._util import MGDL_TO_MMOL as _MGDL_TO_MMOL
from ._util import clamp_pct

# 변환 중심/척도 (SCORE2 공개 알고리즘 구조 상수 — 예측계수 아님)
_AGE_C, _AGE_S = 60.0, 5.0
_SBP_C, _SBP_S = 120.0, 20.0
_TC_C = 6.0               # mmol/L
_HDL_C, _HDL_S = 1.3, 0.5  # mmol/L

# ── 성별 β·S0 (SCORE2 2021 유럽계수 — CRAN RiskScorescvd 16_SCORE2-Asia-Pacific_func.R 전사) ──
# 형식: {"M": {"beta": {var: β}, "s0": S0(10)}, "F": {...}}. 비면 미전사 → 산출 차단.
# 표준 SCORE2 11항 중 당뇨 2항(diabetes·cage×diabetes) 제외한 9항 — 대상=비당뇨(당뇨→None 게이트).
# 비당뇨(diabetes=0)에서 당뇨 2항은 0이라 9항 LP가 원식과 동일 → worked example 10.3% 정확 재현.
# S0(10): 남 0.9605 · 여 0.9776. cage_chdl 부호=+(교호항, R 소스 정합 — 이전 스캐폴드 −0.0426 오타 정정).
_BETA: dict[str, dict] = {
    "M": {
        "beta": {
            "cage": 0.3742, "smoking": 0.6012, "csbp": 0.2777, "ctchol": 0.1458, "chdl": -0.2698,
            "cage_smoking": -0.0755, "cage_csbp": -0.0255, "cage_ctchol": -0.0281, "cage_chdl": 0.0426,
        },
        "s0": 0.9605,
    },
    "F": {
        "beta": {
            "cage": 0.4648, "smoking": 0.7744, "csbp": 0.3131, "ctchol": 0.1002, "chdl": -0.2606,
            "cage_smoking": -0.1088, "cage_csbp": -0.0277, "cage_ctchol": -0.0226, "cage_chdl": 0.0613,
        },
        "s0": 0.9776,
    },
}

# ── region 2단계 보정 스케일 (SCORE2-AP 2025 supplement, 한국 Low region) — 양성별 확보(전사값) ──
# 형식: {"M": (scale1, scale2), "F": (scale1, scale2)}.
_AP_SCALES_KOREA: dict[str, tuple] = {
    "M": (-0.375229965, 0.62020875),
    "F": (-0.986572446, 0.536743779),
}

# 2차 안전 게이트(defense-in-depth): 사람 검증(worked example 정확 재현) 완료 → 활성.
# ①양성 β·S0 검증취득(CRAN RiskScorescvd) ②worked example 50M·Low → 10.3% 정확 재현
# ③당뇨 구조 확정(비당뇨 대상·diabetes→None) 전부 충족(2026-07-06).
_COEF_VERIFIED: bool = True


def coefficients_available() -> bool:
    """SCORE2-AP 산출 활성 여부 — β·한국 스케일 전사 + 검증 모두 필요(fail-safe)."""
    return (bool(_BETA.get("M") and _BETA.get("F"))
            and bool(_AP_SCALES_KOREA.get("M") and _AP_SCALES_KOREA.get("F"))
            and _COEF_VERIFIED)


def _features(*, age, sbp, total_chol, hdl, smoker) -> dict:
    """SCORE2 변환변수 + 연령 교호항(공개 구조)."""
    cage = (float(age) - _AGE_C) / _AGE_S
    csbp = (float(sbp) - _SBP_C) / _SBP_S
    ctchol = float(total_chol) * _MGDL_TO_MMOL - _TC_C
    chdl = (float(hdl) * _MGDL_TO_MMOL - _HDL_C) / _HDL_S
    sm = 1.0 if smoker else 0.0
    return {
        "cage": cage, "smoking": sm, "csbp": csbp, "ctchol": ctchol, "chdl": chdl,
        "cage_smoking": cage * sm, "cage_csbp": cage * csbp,
        "cage_ctchol": cage * ctchol, "cage_chdl": cage * chdl,
    }


def score2ap_cvd_10yr(*, age, sex, total_chol, hdl, sbp, smoker=False, diabetes=False) -> float | None:
    """SCORE2 Asia-Pacific 10년 CVD 위험%(한국 보정). 미전사/미검증 시 None(fail-safe).
    total_chol/hdl: mg/dL · sbp: mmHg. 유효 40–69(외삽 거부). 대상=비당뇨(당뇨→None)."""
    from .sex_util import normalize_sex
    if not coefficients_available():
        return None                       # 미전사/미검증 — 추측 산출 금지
    if diabetes:
        return None                       # 모델 의도: 비당뇨 스크리닝(당뇨는 SCORE2-Diabetes 별도)
    if not (age and total_chol and hdl and sbp):
        return None
    if float(total_chol) <= 0 or float(hdl) <= 0:
        return None
    if not (40 <= float(age) <= 69):      # SCORE2-AP 유효 연령(외삽 거부)
        return None
    sex_key = normalize_sex(sex)
    if sex_key is None:
        return None
    coef = _BETA[sex_key]
    feats = _features(age=age, sbp=sbp, total_chol=total_chol, hdl=hdl, smoker=smoker)
    lp = sum(coef["beta"][k] * feats[k] for k in coef["beta"])  # 변수집합 드리프트는 KeyError로 시끄럽게(테스트 검출)
    uncal = 1 - coef["s0"] ** math.exp(lp)
    uncal = min(max(uncal, 1e-9), 1 - 1e-9)
    scale1, scale2 = _AP_SCALES_KOREA[sex_key]
    calib = 1 - math.exp(-math.exp(scale1 + scale2 * math.log(-math.log(1 - uncal))))
    return clamp_pct(calib)
