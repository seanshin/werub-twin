"""K-CVD (2023) — 한국인 10년 ASCVD 위험엔진 (현지화).

PCE(미국 유도)가 한국인에서 체계적 오보정(남성 과대·여성 과소, 문헌 확정)되므로
검증된 한국 모델 K-CVD를 구현. NHIS-NSC 325,934명 유도, 성별 Cox,
시간의존 AUC 0.846. 계획: kcvd-localization.plan.md · 근거: external-cohort-feasibility.

★ 계수 전사·검증 완료(2026-06-21). 출처 PMC10593588 Table 2 + Supplementary 3(worked example).
  저널(e-epih.org) Supplementary 3 .docx를 직접 취득해 ① 성별 β·S0(10) ② ln(TC)/ln(HDL)는
  **중심화 없이 raw ln 사용**(2일간 게이트였던 "중심화 누락"은 사실 *중심화 부재*가 정답)
  ③ 상호작용(SBP×HTN약·여성 TC×지질약) ④ 요단백 딥스틱 서수(음성=1·trace=2·1+=3·2+=4·3+=5·4+=6,
  중심화=3=1+) 확정. worked example(50세·SBP130·TC180·HDL35·TG160·음성뇨·당뇨·흡연·미치료
  → 남 2.51%/합4.13158·여 1.48%/합2.40164)을 참조벡터로 인코딩(test_kcvd).

수식: risk = [1 − S0(10)^exp(Σ β·x)] × 100.
"""
from __future__ import annotations

import math

from ._util import clamp_pct
from .sex_util import normalize_sex

# ── 중심화 상수 (원논문: age 40·SBP 120·TG 150·요단백 1+(=서수3). ln TC/HDL은 미중심화) ──
_AGE_C = 40.0
_SBP_C = 120.0
_TG_C = 150.0
_URINE_C = 3.0   # 딥스틱 1+ = 서수 3

# ── 유효 적용 범위 (NHIS-NSC 성인 유도 — PCE와 동일 40~79로 보수적 외삽 거부) ──
_AGE_LO, _AGE_HI = 40.0, 79.0
_SBP_LO, _SBP_HI = 60.0, 250.0    # 생리 sanity(범위 밖 입력은 데이터 오류로 보고 미산출)

# ── 검증된 계수 테이블 (PMC10593588 Table 2 + Supplementary 3 교차검증) ──
# beta 키 = 엔진 파생피처명(아래 _features와 일치). 남성=TG, 여성=지질약+TC×지질약 상호작용.
_KCVD_COEF: dict[str, dict] = {
    "M": {
        "beta": {
            "age_c": 0.07605, "smoker": 0.63699, "diabetes": 0.21904,
            "sbp_c": 0.01540, "htn_med": 0.25527, "sbp_htnmed": -0.00921,
            "ln_tc": 0.82618, "ln_hdl": -0.42561, "tg_c": 0.00034,
            "urine_c": 0.20974,
        },
        "s0": 0.9995927,
    },
    "F": {
        "beta": {
            "age_c": 0.09741, "smoker": 0.89538, "diabetes": 0.29067,
            "sbp_c": 0.01353, "htn_med": 0.36764, "sbp_htnmed": -0.00634,
            "ln_tc": 0.27455, "ln_hdl": -0.21176, "lipid_med": -5.03538,
            "ln_tc_lipidmed": 0.90851, "urine_c": 0.28333,
        },
        "s0": 0.9986538,
    },
}

# 2차 안전 게이트(defense-in-depth): 계수·수식 사람 검증 완료(worked example 참조벡터 통과) → True.
_COEF_VERIFIED: bool = True


def coefficients_available() -> bool:
    """K-CVD 산출 활성 여부 — 계수 전사 + 검증 둘 다 필요(fail-safe·추측/오전사 차단)."""
    return bool(_KCVD_COEF.get("M") and _KCVD_COEF.get("F")) and _COEF_VERIFIED


# (2026-09-03 정리) KDIGO 알부민뇨 범주화는 clinical.albuminuria_stage(A1/A2/A3)가 정본 —
# 중복이던 microalbumin_to_proteinuria(프로덕션 미사용) 제거. 딥스틱 서수 근사만 K-CVD 전용 유지.
def microalbumin_to_kcvd_dipstick(mg_per_l: float | None) -> int | None:
    """정량 마이크로알부민(mg/L) → K-CVD 요단백 딥스틱 서수(1~6: 음성1·trace2·1+3·2+4·3+5·4+6).
    HIS 정량 알부민뇨를 딥스틱 등가 서수로 *근사*(딥스틱 직접 가용 시 그 값 우선).
    경계는 KDIGO/임상 근사 — 딥스틱 반정량 대조가 부정확하므로 보수적 매핑."""
    if mg_per_l is None or mg_per_l < 0:
        return None
    if mg_per_l < 30:
        return 1      # 음성 (A1 정상)
    if mg_per_l <= 300:
        return 2      # trace (A2 미세알부민뇨 — 딥스틱 통상 음성~trace)
    if mg_per_l <= 1000:
        return 3      # 1+ (A3 현성 하한)
    if mg_per_l <= 3000:
        return 4      # 2+
    return 5          # 3+


def _features(sex_key: str, *, age, total_chol, hdl, sbp, triglycerides,
              urine_protein, smoker, diabetes, treated_bp, treated_lipid) -> dict:
    """원논문 파생피처 빌더 — 중심화·ln 변환·상호작용·성별 변수집합."""
    htn_med = 1.0 if treated_bp else 0.0
    sbp_c = float(sbp) - _SBP_C
    # 요단백 서수: 미지정 시 중심값(3=1+)으로 중립(기여 0). 음성(1) 입력 시 위험 감소.
    urine_ord = float(urine_protein) if urine_protein is not None else _URINE_C
    f = {
        "age_c": float(age) - _AGE_C,
        "smoker": 1.0 if smoker else 0.0,
        "diabetes": 1.0 if diabetes else 0.0,
        "sbp_c": sbp_c,
        "htn_med": htn_med,
        "sbp_htnmed": sbp_c * htn_med,
        "ln_tc": math.log(float(total_chol)),   # 미중심화(원논문 worked example 준거)
        "ln_hdl": math.log(float(hdl)),          # 미중심화
        "urine_c": urine_ord - _URINE_C,
    }
    if sex_key == "M":
        # 남성식만 TG. 미지정 시 중심값(150)으로 중립.
        tg = float(triglycerides) if triglycerides is not None else _TG_C
        f["tg_c"] = tg - _TG_C
    else:
        lipid_med = 1.0 if treated_lipid else 0.0
        f["lipid_med"] = lipid_med
        f["ln_tc_lipidmed"] = math.log(float(total_chol)) * lipid_med
    return f


def kcvd_ascvd_10yr(*, age, sex, total_chol, hdl, sbp, triglycerides=None,
                    urine_protein=None, smoker=False, diabetes=False,
                    treated_bp=False, treated_lipid=False) -> float | None:
    """K-CVD 10년 ASCVD 위험%(성별식). 계수 미전사/미검증 시 None(fail-safe).
    total_chol/hdl/triglycerides: mg/dL · sbp: mmHg · urine_protein: 딥스틱 서수(1~6, 음성=1).
    triglycerides·urine_protein 미지정 시 중심값(중립) 가정."""
    if not coefficients_available():
        return None                       # 계수 미전사/미검증 — 추측 산출 금지
    if not (age and total_chol and hdl and sbp):
        return None
    if float(total_chol) <= 0 or float(hdl) <= 0:
        return None                       # ln 정의역(>0) 보호
    if not (_AGE_LO <= float(age) <= _AGE_HI):
        return None                       # 유효 연령 외삽 거부(PCE 게이트에 의존 안 함·자체 가드)
    if not (_SBP_LO <= float(sbp) <= _SBP_HI):
        return None                       # 생리 범위 밖 SBP = 데이터 오류 → 미산출
    sex_key = normalize_sex(sex)
    if sex_key is None:                   # 성별 불명 → 성별특이식 산출 금지(침묵 남성 폴백 방지)
        return None
    coef = _KCVD_COEF[sex_key]
    feats = _features(sex_key, age=age, total_chol=total_chol, hdl=hdl, sbp=sbp,
                      triglycerides=triglycerides, urine_protein=urine_protein,
                      smoker=smoker, diabetes=diabetes, treated_bp=treated_bp,
                      treated_lipid=treated_lipid)
    s = sum(coef["beta"][k] * feats[k] for k in coef["beta"])
    risk = 1 - coef["s0"] ** math.exp(s)
    return clamp_pct(risk, digits=2)
