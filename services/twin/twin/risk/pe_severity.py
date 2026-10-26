"""폐색전 중증도 — PESI·sPESI(확진 PE 30일 사망 위험) + 2026 AHA/ACC 임상분류(Category A–E).

트윈 미커버 도메인(PE 확진 후 중증도→처분) 확장. Wells(진단 사전확률·wells.py)의 하류.
계수·해석 권위 출처 전사(날조 금지):
- **PESI**: Aujesky D, Am J Respir Crit Care Med 2005;172:1041-6(원 유도·검증). 11변수 고정 가점,
  등급 I–V(≤65/66–85/86–105/106–125/>125). 30일 사망률 범위 = MDCalc(유도+검증 코호트).
- **sPESI**: Jiménez D, Arch Intern Med 2010;170:1383-9(원 유도). 6항목 각 1점,
  0=저위험(30일 사망 1.0%·유도, RIETE 검증 1.1%) · ≥1=고위험(10.9%·검증 8.9%).
- **Category A–E**: 2026 AHA/ACC 급성 PE 가이드라인(Circulation 2026;doi:10.1161/CIR.0000000000001415).
  중증도 점수(PESI>85·sPESI≥1·Hestia≥1)+심폐기능(트로포닌·RV)+혈역학으로 A–E 계층화.

※ 참고용 임상 의사결정 지원 · 진단 아님. **확진 PE 대상**(사전확률은 Wells). 개별 임상 판단 우선.
"""
from __future__ import annotations

# PESI 등급별 30일 사망률 범위(%) — MDCalc(Aujesky 2005 유도+검증 코호트 범위).
_PESI_CLASS = (
    (65, "I", "very_low", "0.0–1.6", "외래 치료 고려(초저위험)."),
    (85, "II", "low", "1.7–3.5", "외래 치료 고려(저위험)."),
    (105, "III", "intermediate", "3.2–7.1", "입원 권장(중등도)."),
    (125, "IV", "high", "4.0–11.4", "입원 권장 · 상급 모니터링 고려(고위험)."),
    (None, "V", "very_high", "10.0–24.5", "입원 권장 · 상급 모니터링/ICU 고려(초고위험)."),
)


def pesi(*, age, male=None, cancer=False, heart_failure=False, chronic_lung=False,
         hr=None, sbp=None, resp_rate=None, temp=None, altered_mental=False,
         spo2=None) -> dict | None:
    """PESI 폐색전 중증도(확진 PE). 나이 필수(부재 시 None). 가점(Aujesky 2005):
    나이(세=점) · 남성 +10 · 암 +30 · 심부전 +10 · 만성폐질환 +10 · HR≥110 +20 ·
    SBP<100 +30 · RR≥30 +20 · 체온<36℃ +20 · 의식변화 +60 · SpO2<90% +20.

    등급: I ≤65 · II 66–85 · III 86–105 · IV 106–125 · V >125.
    ※ 활력/성별 결측은 0(미충족) 처리 → **과소평가 가능** → missingInputs로 표면화.
    """
    if age is None:
        return None
    comp = {
        "age": int(float(age)),
        "male": 10 if male else 0,
        "cancer": 30 if cancer else 0,
        "heart_failure": 10 if heart_failure else 0,
        "chronic_lung": 10 if chronic_lung else 0,
        "hr110": 20 if (hr is not None and float(hr) >= 110) else 0,
        "sbp100": 30 if (sbp is not None and float(sbp) < 100) else 0,
        "rr30": 20 if (resp_rate is not None and float(resp_rate) >= 30) else 0,
        "temp36": 20 if (temp is not None and float(temp) < 36) else 0,
        "altered_mental": 60 if altered_mental else 0,
        "spo2_90": 20 if (spo2 is not None and float(spo2) < 90) else 0,
    }
    score = sum(comp.values())
    for cut, cls, band, mortality, disp in _PESI_CLASS:
        if cut is None or score <= cut:
            break
    missing = [label for label, v in (("HR", hr), ("SBP", sbp), ("호흡수", resp_rate),
                                      ("체온", temp), ("SpO2", spo2)) if v is None]
    if male is None:
        missing.append("성별")
    return {
        "score": score, "components": comp, "pesiClass": cls, "riskBand": band,
        "mortality30dPct": mortality, "disposition": disp, "missingInputs": missing,
        "source": "PESI(Aujesky AJRCCM 2005 · 등급 사망률 MDCalc)",
        "disclaimer": "참고용 결정지원 · 진단 아님 · 확진 PE 대상 · 결측 항목(0 처리)은 과소평가 가능",
    }


def spesi(*, age, cancer=False, chronic_cardiopulmonary=False,
          hr=None, sbp=None, spo2=None) -> dict | None:
    """sPESI 단순화 폐색전 중증도(확진 PE). 나이 필수(부재 시 None). 각 1점(max 6):
    나이>80 · 암 병력 · 만성 심폐질환(심부전 또는 만성폐질환) · HR≥110 · SBP<100 · SpO2<90%.

    0 = 저위험(30일 사망 1.0%·유도 / 1.1%·RIETE 검증) · ≥1 = 고위험(10.9% / 8.9%).
    ※ 활력 결측은 0(미충족) 처리 → **과소평가 가능** → missingInputs로 표면화.
    """
    if age is None:
        return None
    comp = {
        "age80": 1 if float(age) > 80 else 0,
        "cancer": 1 if cancer else 0,
        "chronic_cardiopulmonary": 1 if chronic_cardiopulmonary else 0,
        "hr110": 1 if (hr is not None and float(hr) >= 110) else 0,
        "sbp100": 1 if (sbp is not None and float(sbp) < 100) else 0,
        "spo2_90": 1 if (spo2 is not None and float(spo2) < 90) else 0,
    }
    score = sum(comp.values())
    if score == 0:
        band, mortality, disp = "low", 1.0, "저위험 — 외래 치료 고려 가능(가이드라인·임상 판단)."
    else:
        band, mortality, disp = "high", 10.9, "고위험 — 입원 권장 · 심폐기능(트로포닌·RV) 평가."
    missing = [label for label, v in (("HR", hr), ("SBP", sbp), ("SpO2", spo2)) if v is None]
    return {
        "score": score, "components": comp, "maxScore": 6, "riskBand": band,
        "mortality30dPct": mortality, "disposition": disp, "missingInputs": missing,
        "source": "sPESI(Jiménez Arch Intern Med 2010)",
        "disclaimer": "참고용 결정지원 · 진단 아님 · 확진 PE 대상 · 결측 항목(0 처리)은 과소평가 가능",
    }


# Category A–E 처분(2026 AHA/ACC 요지 전사 — 상세는 원문 우선).
_CATEGORY_DISP = {
    "A": "무증상 우연발견 — 응급실 귀가 고려(항응고는 혈전 위치/DVT 기준).",
    "B": "증상+저중증 — 조기퇴원/외래 치료 합리적(추적 접근 전제).",
    "C": "고중증 — 입원 · 항응고 · 24–72시간 집중 관찰.",
    "D": "초기 심폐부전(normotensive shock 포함) — 입원 · 혈역학 지원 · 카테터/기계적 치료 고려 가능.",
    "E": "심폐부전 — 고급 치료 권고(혈전용해·카테터/수술 색전제거 · E2는 VA-ECMO 고려).",
}


def pe_category(*, symptomatic=True, spesi_score=None, pesi_class=None,
                troponin_elevated=None, rv_dysfunction=None,
                hypotension_transient=False, hypoperfusion=False,
                hypotension_persistent=False, refractory_shock=False,
                respiratory_compromise=False) -> dict:
    """2026 AHA/ACC 급성 PE 임상분류(Category A–E). 상위 상태 우선 판정:
    E2 불응성 쇼크/심정지 · E1 지속 저혈압(승압제 반응) · D2 일과성 저혈압+관류저하(젖산↑ 등) ·
    D1 일과성 저혈압 · C 고중증(PESI III–V 또는 sPESI≥1; C1 바이오마커/RV 정상 ·
    C2 트로포닌↑ 또는 RV 기능저하 중 1 · C3 둘 다) · A 무증상 우연발견 · B 증상+저중증.
    호흡 수식어 R(저산소/빈호흡/산소요구 증가) 부가.

    ※ 혈역학·바이오마커·RV는 임상 입력(자동 추정 금지 — fail-safe). 중증도 점수 미상 시
    B/C 감별 불가 → category=None(입력 요구 표면화).
    """
    sub = None
    basis = []
    if refractory_shock:
        cat, sub = "E", "E2"
        basis.append("불응성 쇼크/심정지")
    elif hypotension_persistent:
        cat, sub = "E", "E1"
        basis.append("지속/재발 저혈압")
    elif hypotension_transient and hypoperfusion:
        cat, sub = "D", "D2"
        basis.append("일과성 저혈압+관류저하")
    elif hypotension_transient:
        cat, sub = "D", "D1"
        basis.append("일과성 저혈압")
    else:
        elevated = None  # 중증도 점수 기반 B/C 감별(둘 다 미상이면 판정 불가)
        if spesi_score is not None:
            elevated = int(spesi_score) >= 1
            basis.append(f"sPESI {int(spesi_score)}")
        if pesi_class is not None:
            elevated = bool(elevated) or pesi_class in ("III", "IV", "V")
            basis.append(f"PESI {pesi_class}")
        if not symptomatic:
            cat = "A"
            basis.append("무증상 우연발견")
        elif elevated is None:
            return {"category": None, "subcategory": None, "modifier": None,
                    "basis": basis, "disposition": None,
                    "note": "중증도 점수(sPESI/PESI) 미상 → B/C 감별 불가(나이 등 입력 확인)",
                    "source": "2026 AHA/ACC 급성 PE 가이드라인(Circulation 2026)",
                    "disclaimer": "참고용 결정지원 · 진단 아님 · 혈역학/바이오마커/RV는 임상 입력"}
        elif elevated:
            cat = "C"
            # C1은 둘 다 '평가되어 음성'일 때만(미상 포함 시 서브 미정 — 과소분류 방지).
            if troponin_elevated and rv_dysfunction:
                sub = "C3"
            elif troponin_elevated or rv_dysfunction:
                sub = "C2"
            elif troponin_elevated is False and rv_dysfunction is False:
                sub = "C1"
            else:
                sub = None  # 심폐기능 일부/전부 미평가 — C 서브 미정(트로포닌·RV 입력 필요)
        else:
            cat = "B"
    modifier = "R" if respiratory_compromise else None
    label = (sub or cat) + (modifier or "")
    notes = []
    if cat == "C" and sub is None:
        notes.append("심폐기능(트로포닌·RV) 미평가 → C 서브분류 미정")
    return {
        "category": cat, "subcategory": sub, "modifier": modifier, "label": label,
        "basis": basis, "disposition": _CATEGORY_DISP[cat],
        "note": " · ".join(notes) or None,
        "source": "2026 AHA/ACC 급성 PE 가이드라인(Circulation 2026)",
        "disclaimer": "참고용 결정지원 · 진단 아님 · 확진 PE 대상 · 혈역학/바이오마커/RV/증상은 임상 입력 · 처치는 원문 가이드라인 우선",
    }
