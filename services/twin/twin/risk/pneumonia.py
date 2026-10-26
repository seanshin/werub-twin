"""폐렴 중증도 — CURB-65(지역사회획득폐렴 CAP). 입원/ICU 결정지원.

트윈 미커버 도메인(호흡기 감염 중증도) 확장. 계수·해석 권위 출처 전사(날조 금지):
- **CURB-65**: Lim WS, Thorax 2003(원 유도·검증). 30일 사망률·처분 위험군 = MDCalc(0–1/2/≥3).

※ 참고용 임상 의사결정 지원 · 진단 아님. CAP 확진 환자 대상. 개별 임상 판단·가이드라인 우선.
"""
from __future__ import annotations


def curb65(*, age, confusion=False, bun=None, urea_high=None,
           resp_rate=None, sbp=None, dbp=None) -> dict | None:
    """CURB-65 폐렴 중증도(CAP). 나이 필수(부재 시 None). 각 1점(max 5):
    착란 · 요소↑(BUN>19 mg/dL 또는 urea>7 mmol/L) · 호흡수≥30 · SBP<90 또는 DBP≤60 · 나이≥65.

    위험군(MDCalc): 0–1 저(30일 사망 ~1.5%·외래) · 2 중(~9.2%·입원/관찰) · ≥3 고(~22%·입원·4–5 ICU).
    ※ 활력/BUN 결측 항목은 0(미충족) 처리 → **과소평가 가능** → missingInputs로 표면화(임상 확인 필요).
    """
    if age is None:
        return None
    urea_pt = 1 if (urea_high if urea_high is not None
                    else (bun is not None and float(bun) > 19)) else 0
    bp_pt = 1 if ((sbp is not None and float(sbp) < 90)
                  or (dbp is not None and float(dbp) <= 60)) else 0
    comp = {
        "confusion": 1 if confusion else 0,
        "urea": urea_pt,
        "resp_rate": 1 if (resp_rate is not None and float(resp_rate) >= 30) else 0,
        "blood_pressure": bp_pt,
        "age65": 1 if float(age) >= 65 else 0,
    }
    score = sum(comp.values())
    if score <= 1:
        band, mortality, disp = "low", 1.5, "외래 치료 고려(저위험)."
    elif score == 2:
        band, mortality, disp = "moderate", 9.2, "입원 또는 관찰 입원 고려(중등도)."
    else:
        band, mortality, disp = "high", 22.0, "입원 권장 · 4–5점은 ICU 고려(고위험)."
    missing = []
    if urea_high is None and bun is None:
        missing.append("요소(BUN)")
    if resp_rate is None:
        missing.append("호흡수")
    if sbp is None and dbp is None:
        missing.append("혈압")
    return {
        "score": score, "components": comp, "maxScore": 5, "riskBand": band,
        "mortality30dPct": mortality, "disposition": disp, "missingInputs": missing,
        "source": "CURB-65(Lim Thorax 2003 · 사망률/처분 MDCalc)",
        "disclaimer": "참고용 결정지원 · 진단 아님 · CAP 대상 · 착란은 임상 입력 · 결측 항목(0 처리)은 과소평가 가능",
    }
