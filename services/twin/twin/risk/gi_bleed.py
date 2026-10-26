"""상부위장관 출혈 위험 — Glasgow-Blatchford Score(GBS). 내시경 개입/입원 필요 결정지원.

트윈 미커버 도메인(소화기 출혈) 확장 — 5차 검색(2026-09-03) 발굴·검사값 자동계산형.
배점 권위 출처 전사(날조 금지):
- **GBS**: Blatchford O, Lancet 2000;356:1318(원 유도) — 요소·Hb(성별)·SBP·맥박·흑색변·
  실신·간질환·심부전. 최대 23점.
- 저위험 컷오프: **0–1점 외래 관리 가능** = Stanley AJ, BMJ 2017(다기관 국제 검증·i6432) ·
  NICE CG141. 0점 = 원 논문 저위험.

단위: 요소는 혈중 urea mmol/L — 한국 검사 BUN(mg/dL)은 ×0.357 환산(urea[mmol/L]=BUN×0.357).
Hb는 g/dL 밴드(원 논문 g/L ÷10).

※ 참고용 임상 의사결정 지원 · 진단 아님. 상부위장관 출혈 의심/확진 대상. 개별 임상 판단 우선.
"""
from __future__ import annotations

from .sex_util import normalize_sex

_BUN_TO_UREA = 0.357  # BUN mg/dL → urea mmol/L


def _urea_pts(urea: float) -> int:
    if urea >= 25.0:
        return 6
    if urea >= 10.0:
        return 4
    if urea >= 8.0:
        return 3
    if urea >= 6.5:
        return 2
    return 0


def _hb_pts(hb_g_dl: float, sex_key: str) -> int:
    if sex_key == "M":
        if hb_g_dl < 10.0:
            return 6
        if hb_g_dl < 12.0:
            return 3
        if hb_g_dl < 13.0:
            return 1
        return 0
    # 여성
    if hb_g_dl < 10.0:
        return 6
    if hb_g_dl < 12.0:
        return 1
    return 0


def _sbp_pts(sbp: float) -> int:
    if sbp < 90:
        return 3
    if sbp < 100:
        return 2
    if sbp < 110:
        return 1
    return 0


def glasgow_blatchford(*, sex, bun=None, urea=None, hemoglobin=None, sbp=None,
                       pulse=None, melena=False, syncope=False,
                       hepatic_disease=False, cardiac_failure=False) -> dict | None:
    """Glasgow-Blatchford 상부위장관 출혈 위험(0–23). 성별(Hb 밴드)·요소·Hb·SBP 필수(부재 시 None).

    urea(mmol/L) 직접 제공 시 우선, 아니면 bun(mg/dL)×0.357 환산. hemoglobin g/dL. 맥박·흑색변·
    실신·간질환·심부전은 부재 시 0(미충족) — 결측은 과소평가 방향이므로 missingInputs로 표면화.
    0–1점 = 저위험(외래 관리 가능·Stanley BMJ 2017/NICE) · ≥7 고위험(내시경 개입 가능성 높음).
    """
    sex_key = normalize_sex(sex)
    if sex_key is None:               # Hb 밴드가 성별특이 — 불명 시 산출 보류(침묵 폴백 방지)
        return None
    urea_v = float(urea) if urea is not None else (
        float(bun) * _BUN_TO_UREA if bun is not None else None)
    if urea_v is None or hemoglobin is None or sbp is None:
        return None
    if urea_v <= 0 or float(hemoglobin) <= 0 or float(sbp) <= 0:
        return None                   # 데이터 오류(비양수) → 미산출
    comp = {
        "urea": _urea_pts(urea_v),
        "hemoglobin": _hb_pts(float(hemoglobin), sex_key),
        "sbp": _sbp_pts(float(sbp)),
        "pulse": 1 if (pulse is not None and float(pulse) >= 100) else 0,
        "melena": 1 if melena else 0,
        "syncope": 2 if syncope else 0,
        "hepatic_disease": 2 if hepatic_disease else 0,
        "cardiac_failure": 2 if cardiac_failure else 0,
    }
    score = sum(comp.values())
    if score <= 1:
        band = "low"
        note = "저위험(0–1점) — 외래 관리 가능(Stanley BMJ 2017 다기관 검증·NICE). 임상 판단 병행."
    elif score <= 6:
        band = "moderate"
        note = "중등도 — 입원 평가·내시경 시기 임상 판단."
    else:
        band = "high"
        note = "고위험(≥7) — 입원·조기 내시경/수혈 등 개입 가능성 높음."
    missing = []
    if pulse is None:
        missing.append("맥박")
    return {
        "score": score, "components": comp, "maxScore": 23, "riskBand": band,
        "note": note, "ureaMmolL": round(urea_v, 2), "missingInputs": missing,
        "source": "Glasgow-Blatchford(Blatchford Lancet 2000 · 저위험 컷오프 Stanley BMJ 2017/NICE)",
        "disclaimer": "참고용 결정지원 · 진단 아님 · 상부위장관 출혈 의심/확진 대상 · "
                      "흑색변/실신은 임상 입력(부재=0 → 과소평가 가능) · BUN→urea ×0.357 환산",
    }
