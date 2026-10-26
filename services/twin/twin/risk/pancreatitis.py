"""급성 췌장염 중증도 — BISAP(입원 24시간 내 조기 사망위험). 처분/집중치료 결정지원.

트윈 미커버 도메인(췌장염) 확장 — 5차 검색(2026-09-03) 발굴·부분 자동계산형.
배점 권위 출처 전사(날조 금지):
- **BISAP**: Wu BU, Gut 2008;57:1698-703(약 18,000례 유도·18,000례 검증·AUC 0.82).
  각 1점(max 5): **B**UN>25 mg/dL · **I**mpaired mental status(GCS<15) · **S**IRS≥2 ·
  **A**ge>60 · **P**leural effusion(영상).
- SIRS 기준(ACCP/SCCM 표준): 체온 <36 또는 >38℃ · 맥박 >90 · 호흡수 >20(또는 PaCO₂<32) ·
  WBC <4 또는 >12 ×10³/µL(또는 밴드형 >10%).
- 해석(Wu 2008 검증 코호트): **<2점 사망 <1%(저위험)** · **≥3점 5–20%(중증 위험 증가 — 집중 모니터/ICU 평가)**.

※ 참고용 임상 의사결정 지원 · 진단 아님. 급성 췌장염 확진 환자·입원 24시간 내 값 대상.
"""
from __future__ import annotations


def sirs_count(*, temperature=None, pulse=None, resp_rate=None, wbc=None,
               paco2=None, bands_pct=None) -> tuple[int, int]:
    """SIRS 충족 항목 수(0~4)와 평가된 항목 수. 결측 항목은 미충족·미평가로 집계(과소평가 방향)."""
    n = evaluated = 0
    if temperature is not None:
        evaluated += 1
        if float(temperature) < 36.0 or float(temperature) > 38.0:
            n += 1
    if pulse is not None:
        evaluated += 1
        if float(pulse) > 90:
            n += 1
    if resp_rate is not None or paco2 is not None:
        evaluated += 1
        if (resp_rate is not None and float(resp_rate) > 20) or \
                (paco2 is not None and float(paco2) < 32):
            n += 1
    if wbc is not None or bands_pct is not None:
        evaluated += 1
        if (wbc is not None and (float(wbc) < 4.0 or float(wbc) > 12.0)) or \
                (bands_pct is not None and float(bands_pct) > 10):
            n += 1
    return n, evaluated


def bisap(*, age, bun=None, impaired_mental=None, sirs=None, pleural_effusion=False,
          temperature=None, pulse=None, resp_rate=None, wbc=None,
          paco2=None, bands_pct=None) -> dict | None:
    """BISAP 급성 췌장염 조기 사망위험(0–5). 나이 필수(부재 시 None).

    sirs(bool) 직접 제공 시 우선, 아니면 활력·WBC로 SIRS≥2 자동 판정. impaired_mental은
    GCS<15/의식변화(임상 또는 HIS 의식 소싱). wbc 단위 ×10³/µL. 결측 항목은 0(미충족)
    처리 → **과소평가 방향** → missingInputs로 표면화(임상 확인 필요).
    """
    if age is None:
        return None
    n_sirs, n_eval = sirs_count(temperature=temperature, pulse=pulse, resp_rate=resp_rate,
                                wbc=wbc, paco2=paco2, bands_pct=bands_pct)
    sirs_met = bool(sirs) if sirs is not None else n_sirs >= 2
    comp = {
        "bun": 1 if (bun is not None and float(bun) > 25) else 0,
        "impaired_mental": 1 if impaired_mental else 0,
        "sirs": 1 if sirs_met else 0,
        "age60": 1 if float(age) > 60 else 0,
        "pleural_effusion": 1 if pleural_effusion else 0,
    }
    score = sum(comp.values())
    if score >= 3:
        band = "high"
        note = "중증 위험 증가(≥3 — 사망 5–20%·Wu 2008) — 집중 모니터링·ICU 평가·적극 수액/장기부전 감시."
    elif score == 2:
        band = "moderate"
        note = "경계 — 저위험(<1%) 상한. 24시간 내 재평가·악화 감시."
    else:
        band = "low"
        note = "저위험(<2점 사망 <1%·Wu 2008) — 표준 관리·임상 경과 관찰."
    missing = []
    if bun is None:
        missing.append("BUN")
    if impaired_mental is None:
        missing.append("의식상태")
    if sirs is None and n_eval < 4:
        missing.append(f"SIRS 항목 {4 - n_eval}종")
    return {
        "score": score, "components": comp, "maxScore": 5, "riskBand": band, "note": note,
        "sirsCount": (None if sirs is not None else n_sirs),
        "sirsEvaluated": (None if sirs is not None else n_eval),
        "missingInputs": missing,
        "source": "BISAP(Wu Gut 2008 · SIRS=ACCP/SCCM 표준)",
        "disclaimer": "참고용 결정지원 · 진단 아님 · 급성 췌장염 확진·입원 24h 내 값 대상 · "
                      "흉수=영상/임상 입력 · 결측 항목(0 처리)은 과소평가 가능",
    }
