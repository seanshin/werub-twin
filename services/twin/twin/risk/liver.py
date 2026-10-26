"""간질환 위험 점수 — 트윈이 안 다루던 도메인(간)의 공표 점수. 검사값 자동 계산.

CVD/CKD/AF/입원 밖 확장. 계수·해석은 권위 출처 전사(날조 금지):
- **FIB-4**(간섬유화 선별): Sterling R, Hepatology 2006(원식·HCV/HIV). NAFLD/MASLD 컷오프 =
  AGA Clinical Care Pathway 2021. 피팅 계수 없는 순수 산술(공식 자체가 정의).
- **MELD-Na**(말기 간질환 중증도·이식 우선순위·2016 OPTN): 계수 = Kamath Hepatology 2001(MELD),
  나트륨 보정 = Kim NEJM 2008 / OPTN 2016. 3개월 사망률 = Wiesner Gastroenterology 2003.

- **MELD 3.0**(현 UNOS 2023 배분 표준·성별/알부민 추가): Kim Gastroenterology 2021 — MELD-Na와 병기 산출.

※ 참고용 임상 의사결정 지원 · 진단 아님. 개별 임상 판단·가이드라인 우선.
"""
from __future__ import annotations

import math

# MELD-Na 최종 점수 구간별 3개월 사망률(%) — Wiesner 2003(원 MELD 코호트)
_MELD_MORTALITY = ((9, 1.9), (19, 6.0), (29, 19.6), (39, 52.6), (40, 71.3))


def _meld_mortality_pct(score: int) -> float:
    for hi, pct in _MELD_MORTALITY[:-1]:
        if score <= hi:
            return pct
    return _MELD_MORTALITY[-1][1]         # 최종 밴드(점수 상한 40 캡)


def _meld_band(score: int) -> str:
    """MELD 계열 공통 밴드(20↑ 이식평가·30↑ 고위험) — MELD-Na/3.0 중복 제거."""
    return "high" if score >= 30 else ("moderate" if score >= 20 else "low")


def fib4(*, age, ast, alt, platelets) -> dict | None:
    """FIB-4 간섬유화 지수 — 나이·AST·ALT·혈소판(10⁹/L). 진행성 섬유화(F3–F4) 선별. 값 부재 시 None.

    FIB-4 = (나이 × AST[U/L]) / (혈소판[10⁹/L] × √ALT[U/L]).
    컷오프(NAFLD/MASLD·AGA 2021): <1.3 저위험(진행성 섬유화 배제·NPV~90%) · 1.3–2.67 미결정 · >2.67 고위험.
    ※ ≥65세는 저위험 컷오프 2.0 사용(연령 위양성 보정).
    """
    if age is None or ast is None or alt is None or platelets is None:
        return None
    age_v, ast_v, alt_v, plt = float(age), float(ast), float(alt), float(platelets)
    if plt <= 0 or alt_v <= 0:
        return None                       # 0 나눗셈·√ 방지(fail-safe)
    score = (age_v * ast_v) / (plt * math.sqrt(alt_v))
    low_cut = 2.0 if age_v >= 65 else 1.3
    if score < low_cut:
        band = "low"
        note = "진행성 섬유화 저확률(배제·NPV~90%) — 통상 추가검사 불필요·생활습관 관리."
    elif score <= 2.67:
        band = "intermediate"
        note = "미결정 — 2차 비침습 검사(탄성초음파 FibroScan·ELF) 권장."
    else:
        band = "high"
        note = "진행성 섬유화 고확률 — 간전문의 의뢰·정밀 평가."
    return {
        "score": round(score, 2), "riskBand": band, "note": note,
        "lowCutoff": low_cut, "highCutoff": 2.67, "ageAdjusted": age_v >= 65,
        "source": "FIB-4(Sterling Hepatology 2006 · NAFLD 컷오프 AGA 2021)",
        "disclaimer": "참고용 결정지원 · 진단 아님 · 진행성 섬유화 선별(확진 아님) · 급성 간염·수혈 등서 왜곡 가능",
    }


# Child-Pugh 복수·간성뇌증 등급 → 점수(1/2/3). 다양한 표기 허용.
_CP_GRADE = {"none": 1, "absent": 1, "0": 1,
             "slight": 2, "mild": 2, "controlled": 2, "grade1-2": 2, "1-2": 2, "1": 2, "2": 2,
             "moderate": 3, "severe": 3, "refractory": 3, "tense": 3, "grade3-4": 3, "3-4": 3, "3": 3, "4": 3}


def child_pugh(*, bilirubin, albumin, inr, ascites="none", encephalopathy="none") -> dict | None:
    """Child-Pugh 간경변 중증도 등급(Pugh 1973). 총빌리루빈(mg/dL)·알부민(g/dL)·INR 필수(부재 시 None).
    복수·간성뇌증은 등급 입력(none/slight/moderate · none/grade1-2/grade3-4).

    각 1–3점: bili <2/2–3/>3 · alb >3.5/2.8–3.5/<2.8 · INR <1.7/1.7–2.3/>2.3 ·
    복수 none/slight/moderate · 뇌증 none/1–2/3–4. 합 5–15 → Class A(5–6)·B(7–9)·C(10–15).
    1년 생존 ~100/80/45%(StatPearls) · 복부수술 주술기 사망 10/30/70–80%.
    """
    if bilirubin is None or albumin is None or inr is None:
        return None
    bili, alb, inr_v = float(bilirubin), float(albumin), float(inr)
    # 미인식 등급 문자열은 1점(none) 처리하되 **무언 강등 금지** — unrecognizedGrades로 표면화(과소평가 경고).
    unrecognized = [name for name, v in (("ascites", ascites), ("encephalopathy", encephalopathy))
                    if str(v).lower().strip() not in _CP_GRADE]
    comp = {
        "bilirubin": 1 if bili < 2 else (2 if bili <= 3 else 3),
        "albumin": 1 if alb > 3.5 else (2 if alb >= 2.8 else 3),
        "inr": 1 if inr_v < 1.7 else (2 if inr_v <= 2.3 else 3),
        "ascites": _CP_GRADE.get(str(ascites).lower().strip(), 1),
        "encephalopathy": _CP_GRADE.get(str(encephalopathy).lower().strip(), 1),
    }
    score = sum(comp.values())
    if score <= 6:
        cls, band, surv1yr, periop = "A", "low", 100, "10%"
    elif score <= 9:
        cls, band, surv1yr, periop = "B", "moderate", 80, "30%"
    else:
        cls, band, surv1yr, periop = "C", "high", 45, "70–80%"
    warn = (f" ⚠미인식 등급({'·'.join(unrecognized)}) — 1점(none) 가정·과소평가 가능(유효 등급 재입력)."
            if unrecognized else "")
    return {
        "score": score, "childClass": cls, "riskBand": band, "components": comp,
        "unrecognizedGrades": unrecognized or None,
        "survival1yrPct": surv1yr, "perioperativeMortality": periop,
        "note": f"Child-Pugh {cls}({score}점) · 1년 생존 ~{surv1yr}% · 복부수술 주술기 사망 ~{periop}.{warn}",
        "source": "Child-Pugh(Pugh Br J Surg 1973 · 생존 StatPearls)",
        "disclaimer": "참고용 결정지원 · 진단 아님 · 간경변 대상 · 복수/간성뇌증=임상 입력 · 알부민 g/dL 가정",
    }


def meld3(*, bilirubin, inr, creatinine, sodium, albumin, female,
          dialysis_twice_week=False) -> dict | None:
    """MELD 3.0(Kim Gastroenterology 2021·현 UNOS 2023 배분 표준) — 성별·알부민·상호작용 추가.
    빌리루빈·INR·크레아티닌·나트륨·알부민·성별 필수(부재 시 None).

    MELD 3.0 = round(1.33·여성 + 4.56·ln(bili) + 0.82·(137−Na) − 0.24·(137−Na)·ln(bili)
      + 9.09·ln(INR) + 11.14·ln(Cr) + 1.85·(3.5−alb) − 1.83·(3.5−alb)·ln(Cr) + 6). 상한 40.
    경계: bili·INR·Cr ≥1.0 · Cr 상한 **3.0**(주2회+ 투석→3.0) · Na 125–137 · 알부민 1.5–3.5.
    """
    if bilirubin is None or inr is None or creatinine is None or sodium is None \
            or albumin is None or female is None:
        return None
    bili = max(float(bilirubin), 1.0)
    inr_v = max(float(inr), 1.0)
    cr = 3.0 if dialysis_twice_week else float(creatinine)
    cr = min(max(cr, 1.0), 3.0)
    na = min(max(float(sodium), 125.0), 137.0)
    alb = min(max(float(albumin), 1.5), 3.5)
    f = 1.0 if female else 0.0
    raw = (1.33 * f + 4.56 * math.log(bili) + 0.82 * (137 - na)
           - 0.24 * (137 - na) * math.log(bili) + 9.09 * math.log(inr_v)
           + 11.14 * math.log(cr) + 1.85 * (3.5 - alb)
           - 1.83 * (3.5 - alb) * math.log(cr) + 6)
    score = min(round(raw), 40)
    mortality = _meld_mortality_pct(score)
    band = _meld_band(score)
    return {
        "score": score, "riskBand": band, "mortality3moPct": mortality,
        "note": f"MELD 3.0 {score}(현 UNOS 표준·3개월 사망률 ~{mortality}%). 20↑ 이식평가·30↑ 고위험.",
        "source": "MELD 3.0(Kim Gastroenterology 2021 · OPTN 2023 · 사망률 Wiesner 2003 참고)",
        "disclaimer": "참고용 결정지원 · 진단 아님 · 간경변/말기 대상 · Cr 상한 3.0·성별/알부민 반영",
    }


def apri(*, ast, platelets, ast_uln=40.0) -> dict | None:
    """APRI(AST-혈소판 비 지수) — 간섬유화/간경변 선별. AST·혈소판(10⁹/L)만. 값 부재 시 None.

    APRI = (AST[IU/L] / AST 정상상한[40 IU/L]) / 혈소판[10⁹/L] × 100. 피팅 계수 없는 순수 산술.
    컷오프(Wai Hepatology 2003): <0.5 유의섬유화 배제 · 0.5–1.5 미결정 · >1.5 유의섬유화 시사(>2.0 간경변).
    ※ FIB-4와 병용 시 일치도로 신뢰도 상승(가이드라인 비침습 2검사 권장).
    """
    if ast is None or platelets is None:
        return None
    ast_v, plt = float(ast), float(platelets)
    if plt <= 0 or ast_uln <= 0:
        return None                       # 0 나눗셈 방지(fail-safe)
    score = (ast_v / ast_uln) / plt * 100
    if score < 0.5:
        band = "low"
        note = "유의한 섬유화 저확률(배제) — 통상 추가검사 불필요."
    elif score <= 1.5:
        band = "intermediate"
        note = "미결정 — FIB-4·탄성초음파 등 병행 평가."
    else:
        band = "high"
        note = "유의한 섬유화 시사" + (" · >2.0 간경변 시사" if score > 2.0 else "") + " — 간전문의 평가."
    return {
        "score": round(score, 2), "riskBand": band, "note": note,
        "astUln": ast_uln, "cirrhosisCutoff": 2.0,
        "source": "APRI(Wai Hepatology 2003 · AST ULN 40 · WHO 간염 지침)",
        "disclaimer": "참고용 결정지원 · 진단 아님 · 간섬유화 선별 · AST 정상상한 40 IU/L 가정",
    }


def meld_na(*, bilirubin, inr, creatinine, sodium=None, dialysis_twice_week=False) -> dict | None:
    """MELD-Na(2016 OPTN) 말기 간질환 중증도·3개월 사망위험. 총빌리루빈·INR·크레아티닌(mg/dL) 필수.

    MELD = 0.957·ln(Cr) + 0.378·ln(빌리루빈) + 1.120·ln(INR) + 0.6431, ×10 반올림.
    경계: Cr·빌리루빈·INR <1.0 → 1.0 · Cr 최대 4.0(주2회+ 투석 → 4.0 고정) · Na 125–137 클램프.
    MELD>11이면 Na 보정: MELD-Na = MELD + 1.32·(137−Na) − 0.033·MELD·(137−Na). 최종 상한 40.
    """
    if bilirubin is None or inr is None or creatinine is None:
        return None
    bili = max(float(bilirubin), 1.0)
    inr_v = max(float(inr), 1.0)
    cr = 4.0 if dialysis_twice_week else float(creatinine)
    cr = min(max(cr, 1.0), 4.0)
    meld = 0.957 * math.log(cr) + 0.378 * math.log(bili) + 1.120 * math.log(inr_v) + 0.6431
    meld = round(meld * 10)
    score = meld
    na_used = None
    if sodium is not None and meld > 11:
        na_used = min(max(float(sodium), 125.0), 137.0)
        score = round(meld + 1.32 * (137 - na_used) - 0.033 * meld * (137 - na_used))
    score = min(score, 40)
    mortality = _meld_mortality_pct(score)
    band = _meld_band(score)
    return {
        "score": score, "meldBase": meld, "riskBand": band,
        "mortality3moPct": mortality, "sodiumUsed": na_used, "cappedCr": cr == 4.0,
        "note": f"MELD-Na {score}(3개월 사망률 ~{mortality}%). 20↑ 이식평가 고려·30↑ 고위험.",
        "source": "MELD-Na(Kamath 2001 · Na보정 Kim 2008/OPTN 2016 · 사망률 Wiesner 2003)",
        "disclaimer": "참고용 결정지원 · 진단 아님 · 간경변/말기 간질환 대상 · MELD 3.0은 meld3로 병기 산출",
    }
