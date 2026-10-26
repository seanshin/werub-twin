"""만성질환 임상 위험 — 검증식 + 보조 종합지수.

★ Phase 5 P5-1. 단일 스냅샷 → 미래 위험 투영(projection).
- eGFR: CKD-EPI 2021(race-free) — 임상 표준식.
- ASCVD/UKPDS: clinical_pce.py 공인 계수(ACC/AHA PCE·UKPDS56) 사용 — project()에 wiring 완료.
- 종합 위험지수(risk_index): 투명 가중 보조지표(참고용). ASCVD는 White/Other 계수만(AA 미구현).
"""
from __future__ import annotations


def egfr_ckd_epi_2021(creatinine_mg_dl: float, age: float, sex: str) -> float | None:
    """CKD-EPI 2021 eGFR(mL/min/1.73㎡). 성인(≥18) 표준식 — 소아는 Schwartz 별도.
    성별 불명 시 None(성별특이 계수 — 침묵 남성 폴백 방지, 타 계산기와 동일 정책)."""
    if not creatinine_mg_dl or creatinine_mg_dl <= 0 or not age or age < 18:
        return None
    from .sex_util import normalize_sex
    sex_key = normalize_sex(sex)
    if sex_key is None:
        return None
    female = sex_key == "F"
    k = 0.7 if female else 0.9
    a = -0.241 if female else -0.302
    scr = creatinine_mg_dl / k
    egfr = 142 * (min(scr, 1) ** a) * (max(scr, 1) ** -1.200) * (0.9938 ** age)
    if female:
        egfr *= 1.012
    return round(egfr, 1)


def ckd_stage(egfr: float | None) -> str | None:
    if egfr is None:
        return None
    for lo, st in [(90, "G1"), (60, "G2"), (45, "G3a"), (30, "G3b"), (15, "G4")]:
        if egfr >= lo:
            return st
    return "G5"


def acr_mg_g(albumin_mg_l: float | None, urine_creatinine_mg_dl: float | None) -> float | None:
    """요알부민(mg/L)·요크레아티닌(mg/dL) → ACR(mg/g). #8 HIS 게이트(요크레아티닌) 사전배선.

    ACR(mg/g) = 알부민(mg/L) × 100 / 크레아티닌(mg/dL). 표준 검사단위 가정(가정 동반 표기).
    입력 부재/비정상 → None(현행 유지)."""
    if not albumin_mg_l or not urine_creatinine_mg_dl or urine_creatinine_mg_dl <= 0 or albumin_mg_l < 0:
        return None
    return round(albumin_mg_l * 100.0 / urine_creatinine_mg_dl, 1)


def albuminuria_stage(acr: float | None) -> str | None:
    """ACR(mg/g) → KDIGO 알부민뇨 단계(A1<30·A2 30–300·A3>300)."""
    if acr is None or acr < 0:
        return None
    if acr < 30:
        return "A1"
    if acr <= 300:
        return "A2"
    return "A3"


# KDIGO 2012 CKD 위험 히트맵 — 행=eGFR G단계, 열=알부민뇨 A1/A2/A3.
_KDIGO_HEATMAP = {
    "G1":  ("low", "moderate", "high"),
    "G2":  ("low", "moderate", "high"),
    "G3a": ("moderate", "high", "very-high"),
    "G3b": ("high", "very-high", "very-high"),
    "G4":  ("very-high", "very-high", "very-high"),
    "G5":  ("very-high", "very-high", "very-high"),
}


def kdigo_ckd_risk(egfr: float | None, alb_stage: str | None) -> str | None:
    """KDIGO CKD 진행/심혈관 위험범주 — eGFR G × 알부민뇨 A → low/moderate/high/very-high."""
    g = ckd_stage(egfr)
    a = {"A1": 0, "A2": 1, "A3": 2}.get(alb_stage or "")
    if g is None or a is None:
        return None
    return _KDIGO_HEATMAP[g][a]


def _clamp01(x: float) -> float:
    return max(0.0, min(1.0, x))


# 투명 가중치(참고용) — 정규화된 '위험 기여도' 합
_WEIGHTS = {"hba1c": 0.30, "sbp": 0.20, "egfr": 0.20, "ldl": 0.15, "smoker": 0.10, "age": 0.05}


def risk_index(*, age=None, hba1c=None, sbp=None, ldl=None, smoker=False, egfr=None) -> dict:
    """투명 가중 종합 위험지수(0~1) + 기여 인자. ★참고용(공인 엔진 아님)."""
    f = {
        "hba1c": _clamp01(((hba1c or 5.5) - 5.5) / (10.0 - 5.5)),
        "sbp": _clamp01(((sbp or 120) - 120) / (180.0 - 120)),
        "ldl": _clamp01(((ldl or 100) - 100) / (190.0 - 100)),
        "egfr": _clamp01((90 - (egfr if egfr is not None else 90)) / (90.0 - 15)),
        "smoker": 1.0 if smoker else 0.0,
        "age": _clamp01(((age or 40) - 40) / (80.0 - 40)),
    }
    score = round(sum(_WEIGHTS[k] * f[k] for k in _WEIGHTS), 3)
    level = "high" if score >= 0.6 else "medium" if score >= 0.3 else "low"
    contrib = sorted(((k, round(_WEIGHTS[k] * f[k], 3)) for k in _WEIGHTS), key=lambda x: -x[1])
    return {"score": score, "level": level, "contributors": contrib}


def _model_summary(prevent, ascvd, kcvd, score2ap, ukpds, egfr) -> dict:
    """산출된 위험모델의 검증 수준 요약(거버넌스 §7). 값이 있는 모델만 포함."""
    from .model_registry import summary
    active = []
    if prevent is not None:
        active.append("PREVENT")
    if ascvd is not None:
        active.append("PCE")
    if kcvd is not None:
        active.append("K-CVD")          # preferred·FHIR 기록 모델 — §7 요약에 반드시 포함
    if score2ap is not None:
        active.append("SCORE2-AP")      # 범아시아 교차검증 모델 — 산출 시 §7 요약 포함
    if ukpds is not None:
        active.append("UKPDS56")
    if egfr is not None:
        active.append("CKD-EPI")
    return summary(active)


def project(*, age=None, sex="U", creatinine=None, hba1c=None, sbp=None, ldl=None,
            hdl=None, total_chol=None, smoker=False, diabetes=False, treated_bp=False,
            bmi=None, triglycerides=None, urine_protein=None, treated_lipid=False,
            smoker_known=False, acr=None, pregnant=False) -> dict:
    """스냅샷 → 위험 투영. eGFR(CKD-EPI)+ASCVD 10년(PCE, 검증식) + 종합지수(참고용)."""
    from .clinical_kcvd import coefficients_available, kcvd_ascvd_10yr
    from .clinical_pce import ascvd_category, ascvd_pce_10yr, ukpds56_chd_10yr
    from .clinical_prevent import available as prevent_available
    from .clinical_prevent import prevent_risk
    egfr = egfr_ckd_epi_2021(creatinine, age, sex) if creatinine else None
    # 랩에 SBP 없으면 기본값(120, assumed). sbp=0(데이터 오류)은 대체하지 않음 — 각 모델 가드가 미산출.
    sbp_eff = sbp if sbp is not None else 120
    ascvd = ascvd_pce_10yr(age=age, sex=sex, total_chol=total_chol, hdl=hdl,
                           sbp=sbp_eff, treated_bp=treated_bp, smoker=smoker, diabetes=diabetes)
    # K-CVD(한국 현지화·검증 라이브) — 미검증/적응 밖이면 None(fail-safe).
    # TG(남성)·요단백(딥스틱 서수)·지질약 보유 시 정밀화, 부재 시 중심값(중립) 가정.
    kcvd = kcvd_ascvd_10yr(age=age, sex=sex, total_chol=total_chol, hdl=hdl, sbp=sbp_eff,
                           triglycerides=triglycerides, urine_protein=urine_protein,
                           smoker=smoker, diabetes=diabetes, treated_bp=treated_bp,
                           treated_lipid=treated_lipid)  # 자체 가드 완비(연령·SBP·정의역) — PCE 결과에 비결합
    # SCORE2 Asia-Pacific(한국 보정) — 범아시아 교차검증. 계수·스케일 미전사면 None(fail-safe).
    from .clinical_score2ap import coefficients_available as score2ap_available
    from .clinical_score2ap import score2ap_cvd_10yr
    score2ap = score2ap_cvd_10yr(age=age, sex=sex, total_chol=total_chol, hdl=hdl,
                                 sbp=sbp_eff, smoker=smoker, diabetes=diabetes)  # 자체 가드(40–69·비당뇨·정의역)
    # AHA PREVENT(현대 국제·+심부전) — 검증·라이브. ASCVD/총CVD/HF × 10·30년 병기.
    # add-on 자동 선택: HbA1c(당뇨 정밀화)·UACR(#8 결선·신장 정밀화)·둘 다면 full(결측 SDI 지표).
    def _prv(outcome, horizon):
        return prevent_risk(age=age, sex=sex, total_chol=total_chol, hdl=hdl, sbp=sbp_eff,
                            egfr=egfr, bmi=bmi, diabetes=diabetes, smoker=smoker, treated_bp=treated_bp,
                            hba1c=hba1c, acr=acr, outcome=outcome, horizon=horizon) if (age and 30 <= age <= 79) else None
    prevent = _prv("ascvd", 10)
    prevent_ascvd30 = _prv("ascvd", 30)
    prevent_cvd10 = _prv("cvd", 10)
    prevent_hf10 = _prv("hf", 10)
    ukpds = ukpds56_chd_10yr(age=age, sex=sex, hba1c=hba1c, sbp=sbp_eff,
                             total_chol=total_chol, hdl=hdl, smoker=smoker) if diabetes else None
    if pregnant:
        # 임신 — 일반 CVD 위험모델(PCE·K-CVD·SCORE2-AP·PREVENT·UKPDS) 적응 밖 → 미산출.
        # 사유는 applicability/note로 표기(임산부에 일반 위험% 표시 방지 — applicability §의도 결선).
        ascvd = kcvd = score2ap = ukpds = None
        prevent = prevent_ascvd30 = prevent_cvd10 = prevent_hf10 = None
    from .applicability import evaluate, summary_note
    appl = evaluate(age=age, diabetes=diabetes, pregnant=pregnant)
    pediatric = appl["pediatric"]
    idx = None if not appl["risk_index"]["applicable"] else risk_index(
        age=age, hba1c=hba1c, sbp=sbp_eff, ldl=ldl, smoker=smoker, egfr=egfr)
    note = summary_note(appl)
    # PCE 인구 적합성 — 한국인 오보정(문헌 확정): 남성 과대·여성 과소예측(PMID 26255683·PMC7332332).
    ascvd_caution = ("ACC/AHA PCE는 ~2배 과대예측·한국인 보정오차 보고. "
                     "AHA PREVENT(현대·검증) 또는 한국 K-CVD 권장 — PCE 절대위험 해석 주의."
                     ) if ascvd is not None else None
    # K-CVD 입력 가정 노출(C3) — TG(남성식)·요단백 결측 시 중심값(중립) 대체. 가정 사실 표면화.
    from .sex_util import normalize_sex
    kcvd_assumed = []
    if kcvd is not None:
        if urine_protein is None:
            kcvd_assumed.append("urineProtein")
        if triglycerides is None and normalize_sex(sex) == "M":
            kcvd_assumed.append("triglycerides")
    # preferred 모델 검증수준 caveat(C2): K-CVD는 인구적합·계수검증 완료이나 예후 자체검증(P2)은 진행중.
    preferred = "K-CVD" if kcvd is not None else ("PREVENT" if prevent is not None else "PCE")
    preferred_note = ("K-CVD=한국인 인구적합·worked-example 검증(예후 코호트 자체검증 진행중). "
                      "PREVENT=참조 vignette 검증. 임상 판단은 다모델 종합." if kcvd is not None
                      else None)
    _alb_stage = albuminuria_stage(acr)
    return {
        "egfr": egfr, "ckdStage": ckd_stage(egfr),
        "acr": acr,                                       # ACR(mg/g) — #8 요크레아티닌 결선 시 산출
        "albuminuriaStage": _alb_stage,                   # KDIGO A1/A2/A3
        "kdigoCkdRisk": kdigo_ckd_risk(egfr, _alb_stage),  # KDIGO 위험범주(eGFR×ACR)
        "ascvd10yrPct": ascvd, "ascvdCategory": ascvd_category(ascvd),
        "ascvdCaution": ascvd_caution,
        "kcvdAscvd10yrPct": kcvd,                       # 한국 현지화(계수 전사 시 산출)
        "kcvdAvailable": coefficients_available(),      # False=계수 미전사(엔진 대기)
        "score2apCvd10yrPct": score2ap,                 # SCORE2 Asia-Pacific(한국 보정·라이브·비당뇨)
        "score2apAvailable": score2ap_available(),      # True=활성(양성 계수·스케일 검증)
        "preventAscvd10yrPct": prevent,                 # AHA PREVENT(현대 국제·검증·라이브)
        "preventAscvd30yrPct": prevent_ascvd30,         # 30년 ASCVD(장기·청년 유용)
        "preventCvd10yrPct": prevent_cvd10,             # 총 CVD 10년
        "preventHf10yrPct": prevent_hf10,               # 심부전 10년(PREVENT 차별 차원)
        "preventModel": (("PREVENT-full" if (hba1c and acr) else
                          "PREVENT+UACR" if acr else
                          "PREVENT+HbA1c" if hba1c else "PREVENT")
                         if prevent is not None else None),
        "bmiMeasured": bmi is not None,                 # 실 BMI 사용 여부(HF caveat 제어)
        "preventAvailable": prevent_available(),
        # 거버넌스 §7 — 산출된 모델의 검증 수준(구현→타당도→예후) 표기
        "modelValidation": _model_summary(prevent, ascvd, kcvd, score2ap, ukpds, egfr),
        "preferredAscvdModel": preferred,
        "preferredModelNote": preferred_note,           # 검증수준 caveat(C2)
        "kcvdInputsAssumed": kcvd_assumed,              # 중립 대체된 K-CVD 입력(C3)
        "ukpdsChd10yrPct": ukpds,  # 당뇨 특이(UKPDS 56 CHD), 비당뇨/소아는 None
        "pediatric": pediatric, "note": note, "applicability": appl,
        "ascvdSbpAssumed": (sbp is None and not pediatric),
        "smokerAssumed": (not smoker_known and not pediatric),  # HIS 흡연 미제공 → 비흡연 가정(C3)
        "riskIndex": (idx["score"] if idx else None), "riskLevel": (idx["level"] if idx else None),
        "contributors": (idx["contributors"] if idx else []),
        # inputs 에코 = whatif()/treatment_scenarios() 재투영의 base — project() 전 입력을 보존해야
        # what-if "after"가 무관 입력을 기본값으로 되돌리며 델타를 오염시키지 않는다.
        "inputs": {"age": age, "sex": sex, "creatinine": creatinine, "hba1c": hba1c,
                   "sbp": sbp, "ldl": ldl, "hdl": hdl, "total_chol": total_chol,
                   "smoker": smoker, "diabetes": diabetes, "treated_bp": treated_bp,
                   "bmi": bmi, "triglycerides": triglycerides, "urine_protein": urine_protein,
                   "treated_lipid": treated_lipid, "smoker_known": smoker_known,
                   "acr": acr, "pregnant": pregnant},
        "disclaimer": "ASCVD=ACC/AHA Pooled Cohort(한국인 보정주의·K-CVD 권장)·eGFR=CKD-EPI 2021 · K-CVD 예후 자체검증 진행중(인구적합·계수검증 완료) · 종합지수는 참고용 · 진단 아님",
    }


# What-if 델타 추적 지표 — 전 위험모델 패널(치료 효과 정량)
_WHATIF_METRICS = ("egfr", "riskIndex", "ascvd10yrPct", "preventAscvd10yrPct",
                   "preventAscvd30yrPct", "preventCvd10yrPct", "preventHf10yrPct",
                   "kcvdAscvd10yrPct", "ukpdsChd10yrPct", "score2apCvd10yrPct")


def whatif(base: dict, changes: dict) -> dict:
    """생활습관·복약 시나리오 적용 → 재투영 + 전 위험모델 델타."""
    merged = {**(base.get("inputs") or {}), **changes}
    after = project(**merged)
    delta = {}
    for k in _WHATIF_METRICS:
        a, b = base.get(k), after.get(k)
        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            delta[k] = round(b - a, 3)
    return {"after": after, "delta": delta, "changes": changes}


def treatment_scenarios(base: dict) -> dict:
    """치료 중재 What-if — 위험엔진이 *모델링하는* 치료 레버 토글(시나리오·가정·비예측).
    적용 가능 환자에게만(흡연자·고혈압·당뇨·고지혈) 제시. 의사결정 보조 비교용."""
    inp = base.get("inputs") or {}
    defs = []
    if inp.get("smoker"):
        defs.append(("smoking_cessation", "금연", {"smoker": False}))
    if (inp.get("sbp") or 0) > 130:
        defs.append(("bp_control", "혈압 조절(목표 130·치료)", {"sbp": 130, "treated_bp": True}))
    if inp.get("diabetes") and (inp.get("hba1c") or 0) > 7.0:
        defs.append(("glycemic_control", "혈당 조절(HbA1c 7.0)", {"hba1c": 7.0}))
    if inp.get("total_chol"):
        defs.append(("statin", "스타틴(중강도·총콜레스테롤 −25% 가정)",
                     {"total_chol": round(float(inp["total_chol"]) * 0.75, 1), "treated_lipid": True}))
    out = {}
    for key, label, changes in defs:
        wf = whatif(base, changes)
        out[key] = {"label": label, "changes": changes, "delta": wf["delta"],
                    "note": "시나리오(가정)·예측 아님 — 위험엔진 치료 레버 기반"}
    return out
