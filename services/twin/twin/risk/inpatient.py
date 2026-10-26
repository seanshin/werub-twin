"""입원 환자 위험 점수(예방·모니터링) — 트윈이 안 다루던 고가치 조건의 공표 점수.

CVD/CKD 밖 확장. 계수·해석은 권위 출처 전사(날조 금지):
- **Padua Prediction Score**(정맥혈전 VTE·내과 입원): Barbar JTH 2010. ≥4 고위험(예방 권장).
- **Caprini RAM 2005**(정맥혈전 VTE·외과): Caprini Dis Mon 2005. 가중 인자 합·위험 층화.
- **KDIGO AKI 병기**(급성신손상): KDIGO 2012 임상진료지침. 혈청 크레아티닌 기준.
- **AWOL**(섬망 위험·내과 입원): Douglas J Hosp Med 2013. 4항목·점수별 발생률.

※ 참고용 임상 의사결정 지원 · 진단 아님. 개별 임상 판단·가이드라인 우선.
"""
from __future__ import annotations

# Caprini 2005 위험 인자 → 가중치(원 2005 표 전사·다출처 정합: 가족력 VTE=3점).
_CAPRINI_1PT = frozenset({
    "minor_surgery", "recent_major_surgery", "varicose_veins", "ibd", "swollen_legs",
    "acute_mi", "chf", "sepsis", "lung_disease", "copd", "bed_rest_medical",
    "pregnancy_postpartum", "oral_contraceptives", "recurrent_abortion",
})
_CAPRINI_2PT = frozenset({
    "arthroscopic_surgery", "major_open_surgery", "laparoscopic_surgery", "malignancy",
    "confined_bed_72h", "plaster_cast", "central_venous_access",
})
_CAPRINI_3PT = frozenset({
    "prior_vte", "family_history_vte", "factor_v_leiden", "prothrombin_20210a",
    "lupus_anticoagulant", "anticardiolipin", "elevated_homocysteine", "hit",
    "other_thrombophilia",
})
_CAPRINI_5PT = frozenset({
    "elective_arthroplasty", "hip_pelvis_leg_fracture", "stroke",
    "multiple_trauma", "spinal_cord_injury",
})
_CAPRINI_ALL = _CAPRINI_1PT | _CAPRINI_2PT | _CAPRINI_3PT | _CAPRINI_5PT


def caprini_vte(*, age=None, bmi=None, factors=()) -> dict:
    """Caprini VTE 위험 평가(2005·외과 예방). 가중 인자 합. 나이/BMI 자동 가점 + 인자 집합.

    나이: 41–60 +1 · 61–74 +2 · ≥75 +3. BMI>25 +1. 그 외 인자 1/2/3/5점(원 2005 표).
    층화: 0–1 저(기계적/조기거동) · 2 중(기계적) · 3–4 고(약물+기계적) · ≥5 최고(약물+기계적·연장).
    ※ 나이/BMI 외 인자는 임상 입력(자동감지+오버라이드) — 미입력은 미충족(과소평가 가능·표면화).
    """
    active = {f for f in factors if f in _CAPRINI_ALL}
    unknown = [f for f in factors if f not in _CAPRINI_ALL]
    age_pt = 0
    if age is not None:
        a = float(age)
        age_pt = 3 if a >= 75 else (2 if a >= 61 else (1 if a >= 41 else 0))
    bmi_pt = 1 if (bmi is not None and float(bmi) > 25) else 0
    factor_pts = (len(active & _CAPRINI_1PT) + 2 * len(active & _CAPRINI_2PT)
                  + 3 * len(active & _CAPRINI_3PT) + 5 * len(active & _CAPRINI_5PT))
    score = age_pt + bmi_pt + factor_pts
    if score <= 1:
        band, rec = "low", "저위험 — 조기 거동/기계적 예방(금기 없으면)."
    elif score == 2:
        band, rec = "moderate", "중등도 — 기계적 예방(간헐 공기압박) 권장."
    elif score <= 4:
        band, rec = "high", "고위험 — 약물 예방(LMWH/UFH)+기계적 예방(출혈 위험 평가)."
    else:
        band, rec = "highest", "최고위험 — 약물+기계적 예방·연장(7–10일+)·개별 평가."
    return {
        "score": score, "riskBand": band, "recommendation": rec,
        "agePoints": age_pt, "bmiPoints": bmi_pt, "factorPoints": factor_pts,
        "activeFactors": sorted(active), "unknownFactors": unknown,
        "source": "Caprini RAM(Caprini Dis Mon 2005 · 층화 다출처 정합)",
        "disclaimer": "참고용 결정지원 · 진단 아님 · 외과 VTE 예방 대상 · 인자 미입력은 미충족(과소평가 가능)",
    }


def padua_vte(*, age, active_cancer=False, previous_vte=False, reduced_mobility=False,
              thrombophilia=False, recent_trauma_surgery=False, heart_resp_failure=False,
              acute_mi_stroke=False, acute_infection_rheum=False, bmi=None,
              hormonal_treatment=False) -> dict:
    """Padua 정맥혈전(VTE) 위험 — 내과 입원. ≥4 고위험 → 약물 혈전예방 권장(금기 없으면).

    가점: 활동성암·이전VTE·거동제한·혈전성향 각 3 · 최근(≤1M)외상/수술 2 ·
    ≥70세·심/호흡부전·급성MI/뇌졸중·급성감염/류마티스·비만(BMI≥30)·호르몬치료 각 1(max 20).
    """
    comp = {
        "active_cancer": 3 if active_cancer else 0,
        "previous_vte": 3 if previous_vte else 0,
        "reduced_mobility": 3 if reduced_mobility else 0,
        "thrombophilia": 3 if thrombophilia else 0,
        "recent_trauma_surgery": 2 if recent_trauma_surgery else 0,
        "elderly": 1 if (age is not None and float(age) >= 70) else 0,
        "heart_resp_failure": 1 if heart_resp_failure else 0,
        "acute_mi_stroke": 1 if acute_mi_stroke else 0,
        "acute_infection_rheum": 1 if acute_infection_rheum else 0,
        "obesity": 1 if (bmi is not None and float(bmi) >= 30) else 0,
        "hormonal": 1 if hormonal_treatment else 0,
    }
    score = sum(comp.values())
    if score >= 4:
        band = "high"
        rec = "고위험(≥4) — 금기(활동성 출혈·혈소판 감소·CrCl<30) 없으면 약물 혈전예방(LMWH/UFH) 권장."
        vte_pct = 11.0    # Barbar 2010: 예방 미시행 시 ~11%
    else:
        band = "low"
        rec = "저위험(<4) — 약물 예방 일반적 불필요, 조기 거동 권장."
        vte_pct = 0.3
    return {
        "score": score, "components": comp, "maxScore": 20, "riskBand": band,
        "recommendation": rec, "vteRateNoProphylaxisPct": vte_pct,
        "source": "Padua Prediction Score(Barbar JTH 2010)",
        "disclaimer": "참고용 결정지원 · 진단 아님 · 예방 금기(출혈·혈소판·CrCl<30) 별도 확인",
    }


def kdigo_aki_stage(*, current_cr, baseline_cr) -> dict | None:
    """KDIGO 2012 급성신손상(AKI) 병기 — 혈청 크레아티닌(mg/dL) 기준. 값 부재 시 None.

    급성 상승(≥1.5배 또는 ≥0.3mg/dL) 있을 때만 병기(만성 안정 고Cr 오탐 방지):
    Stage1=1.5–1.9배 또는 ≥0.3↑ · Stage2=2.0–2.9배 · Stage3=≥3배 또는 ≥4.0mg/dL.
    ※ 소변량 기준은 별도(통상 미가용) — 크레아티닌 기준만.
    """
    if current_cr is None or baseline_cr is None:
        return None
    cur, base = float(current_cr), float(baseline_cr)
    if base <= 0 or cur <= 0:
        return None
    ratio = cur / base
    abs_inc = cur - base
    acute = ratio >= 1.5 or abs_inc >= 0.3      # AKI 존재 여부(급성 성분)
    if not acute:
        stage, band, note = 0, "none", "급성 크레아티닌 상승 없음 — AKI 기준 미충족."
    else:
        if ratio >= 3.0 or cur >= 4.0:
            stage, band = 3, "high"
        elif ratio >= 2.0:
            stage, band = 2, "high"
        else:
            stage, band = 1, "moderate"
        note = f"AKI Stage {stage}(KDIGO) — 크레아티닌 {base}→{cur} mg/dL({ratio:.1f}배). 신독성 약물·조영제·용량조정 재평가."
    return {
        "stage": stage, "riskBand": band, "note": note,
        "currentCr": round(cur, 2), "baselineCr": round(base, 2),
        "ratio": round(ratio, 2), "absoluteIncrease": round(abs_inc, 2),
        "source": "KDIGO 2012 AKI 임상진료지침(크레아티닌 기준)",
        "disclaimer": "참고용 결정지원 · 진단 아님 · 소변량 기준 별도 · 기저치 정확성 의존",
    }


# AWOL 점수별 섬망 발생률(%) — Douglas 2013 결합 코호트
_AWOL_INCIDENCE = {0: 2.0, 1: 4.0, 2: 14.0, 3: 20.0, 4: 64.0}


def awol_delirium(*, age, cannot_spell_world_backward=False, disoriented=False,
                  illness_severe=False) -> dict | None:
    """AWOL 섬망 위험 — 내과 입원(입원 시점 층화). 나이 필수. 점수별 발생률(Douglas 2013).

    가점(각 1): 나이≥80 · 'WORLD' 거꾸로 철자 실패 · 장소 지남력 저하 · 중등도+ 질병중증도(간호사 평가).
    ≥3 고위험(발생률 20~64%) · 2 중등도(14%) · ≤1 저위험(2~4%).
    """
    if age is None:
        return None
    comp = {
        "age80": 1 if float(age) >= 80 else 0,
        "spell_world_fail": 1 if cannot_spell_world_backward else 0,
        "disoriented": 1 if disoriented else 0,
        "illness_severity": 1 if illness_severe else 0,
    }
    score = sum(comp.values())
    band = "high" if score >= 3 else ("intermediate" if score == 2 else "low")
    note = ("고위험 — 섬망 예방 번들(수면·거동·수분·약물 검토·지남력 지지) 적용."
            if band == "high" else
            "중등도 — 예방 번들 고려·재평가." if band == "intermediate" else
            "저위험 — 표준 관리·재평가.")
    return {
        "score": score, "components": comp, "maxScore": 4, "riskBand": band,
        "deliriumIncidencePct": _AWOL_INCIDENCE[score], "note": note,
        "source": "AWOL Tool(Douglas J Hosp Med 2013)",
        "disclaimer": "참고용 결정지원 · 진단 아님 · 인지항목(철자·지남력·중증도) 임상 입력 필요",
    }
