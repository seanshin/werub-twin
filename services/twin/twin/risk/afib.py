"""심방세동 항응고 결정지원 — CHA₂DS₂-VASc(뇌졸중 위험) · HAS-BLED(출혈 위험).

공표된 가점 시스템 + 가이드라인 권고. 계수·해석은 권위 출처에서 전사(날조 금지):
- **CHA₂DS₂-VASc**: Lip GYH, Chest 2010(원 스코어). 연간 뇌졸중/색전률(%) = Friberg 2012
  (Eur Heart J, n=182,678 스웨덴 코호트). 항응고 권고 임계 = ESC 2020 AF 가이드라인.
- **HAS-BLED**: Pisters R, Chest 2010(Euro Heart Survey). ≥3 = 고위험(수정가능 인자 관리 신호,
  항응고 **금기 아님**).

※ 참고용 임상 의사결정 지원 · 진단 아님. 개별 임상 판단·가이드라인 우선. 심방세동 확진 환자 대상.
"""
from __future__ import annotations

from .sex_util import normalize_sex

# Friberg 2012 연간 뇌졸중/전신색전 위험(% / 년) — CHA₂DS₂-VASc 점수별
_CVASC_STROKE_PCT = {0: 0.2, 1: 0.6, 2: 2.2, 3: 3.2, 4: 4.8, 5: 7.2, 6: 9.7, 7: 11.2, 8: 10.8, 9: 12.2}


def cha2ds2_vasc(*, age, sex, chf=False, hypertension=False, diabetes=False,
                 prior_stroke=False, vascular_disease=False) -> dict | None:
    """CHA₂DS₂-VASc 뇌졸중 위험(심방세동). 나이·성별 필수(부재 시 None·fail-safe).

    가점: CHF+1 · HTN+1 · Age65-74+1 · Age≥75+2 · DM+1 · Stroke/TIA/색전+2 · 혈관질환+1 · 여성+1(max 9).
    권고(ESC 2020): 비성별 위험인자 ≥2 → 항응고 권장 · =1 → 고려 · =0 → 불필요.
    """
    sex_key = normalize_sex(sex)
    if age is None or sex_key is None:
        return None                       # 성별 불명 → 산출 차단(추측 금지)
    age = float(age)
    comp = {}
    comp["chf"] = 1 if chf else 0
    comp["hypertension"] = 1 if hypertension else 0
    comp["age"] = 2 if age >= 75 else (1 if age >= 65 else 0)
    comp["diabetes"] = 1 if diabetes else 0
    comp["stroke_tia"] = 2 if prior_stroke else 0
    comp["vascular"] = 1 if vascular_disease else 0
    comp["female"] = 1 if sex_key == "F" else 0
    score = sum(comp.values())
    nonsex = score - comp["female"]       # 성별 제외 위험인자 점수(권고 판정 기준)
    if nonsex >= 2:
        band, rec = "high", "항응고 권장(OAC) — 금기 없으면 DOAC 우선(ESC 2020 Class I)."
    elif nonsex == 1:
        band, rec = "intermediate", "항응고 고려(개별 위험/선호 반영, ESC 2020 Class IIa)."
    else:
        band, rec = "low", "항응고 불필요(순 성별 위험만) — 재평가 지속."
    return {
        "score": score, "components": comp, "maxScore": 9,
        "annualStrokePct": _CVASC_STROKE_PCT.get(score),
        "riskBand": band, "recommendation": rec,
        "source": "CHA₂DS₂-VASc(Lip 2010) · 연간위험 Friberg 2012 · 권고 ESC 2020",
        "disclaimer": "참고용 결정지원 · 진단 아님 · 심방세동 확진 대상",
    }


def has_bled(*, age, hypertension_uncontrolled=False, abnormal_renal=False, abnormal_liver=False,
             prior_stroke=False, bleeding_history=False, labile_inr=False,
             antiplatelet_nsaid=False, alcohol_excess=False) -> dict | None:
    """HAS-BLED 출혈 위험(항응고). 나이 필수. ≥3 고위험(수정가능 인자 관리 신호·금기 아님).

    가점(각 1): 조절안된 HTN(SBP>160)·비정상 신기능(투석/이식/Cr>2.26)·비정상 간기능(간경변/효소↑)·
    뇌졸중·출혈력/소인·불안정 INR(TTR<60%)·고령(>65)·약물(항혈소판/NSAID)·과음(≥8잔/주). max 9.
    """
    if age is None:
        return None
    comp = {
        "hypertension": 1 if hypertension_uncontrolled else 0,
        "renal": 1 if abnormal_renal else 0,
        "liver": 1 if abnormal_liver else 0,
        "stroke": 1 if prior_stroke else 0,
        "bleeding": 1 if bleeding_history else 0,
        "labile_inr": 1 if labile_inr else 0,
        "elderly": 1 if float(age) > 65 else 0,
        "drugs": 1 if antiplatelet_nsaid else 0,
        "alcohol": 1 if alcohol_excess else 0,
    }
    score = sum(comp.values())
    if score >= 3:
        band = "high"
        note = "고위험(≥3) — 수정가능 인자(혈압·INR·병용약·음주) 교정 + 밀착 모니터링. 항응고 금기 아님."
    else:
        band = "low"
        note = "출혈 저위험 — 표준 관리."
    return {
        "score": score, "components": comp, "maxScore": 9,
        "riskBand": band, "note": note,
        "source": "HAS-BLED(Pisters 2010, Euro Heart Survey)",
        "disclaimer": "참고용 결정지원 · 진단 아님 · 수정가능 인자 관리 신호(금기 아님)",
    }
