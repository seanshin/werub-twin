"""임상 모델 적응(applicability) 가드레일 — 단일 소스.

소아에 성인 ASCVD 적용 버그를 일반화: (모델 × 인구)별 적응 규칙을 한 곳에서 판정.
적응 밖이면 미산출 + 표준 사유. 전 임상 출력(위험·SBAR·CDS)이 경유.
"""
from __future__ import annotations


def _rule(ok: bool, reason: str) -> dict:
    return {"applicable": bool(ok), "reason": (None if ok else reason)}


def evaluate(*, age=None, diabetes: bool = False, race: str | None = None,
             pregnant: bool = False) -> dict:
    """모델별 적응 가능 여부 + 사유. 인구 특성으로 판정."""
    adult = age is not None and age >= 18
    in_ascvd = age is not None and 40 <= age <= 79
    appl = {
        "ascvd": _rule(in_ascvd and not pregnant, "ASCVD PCE 적응 40~79세(임신 제외) 밖"),
        "ukpds": _rule(age is not None and age >= 40 and diabetes, "UKPDS는 성인(≥40)·당뇨에 적용"),
        "ckd_epi": _rule(adult, "CKD-EPI 2021은 성인(≥18) — 소아는 Schwartz 식"),
        "risk_index": _rule(adult, "종합 위험지수는 성인(≥18) 기준"),
        "pediatric": not adult,
        "pregnant": bool(pregnant),
    }
    return appl


def summary_note(appl: dict) -> str | None:
    """미적용 사유 요약(임상 카드 표기용). 전부 적용이면 None."""
    if appl.get("pediatric"):
        return "소아(<18세) — 성인 심혈관/신장 위험모델(ASCVD·UKPDS·CKD-EPI) 미적용 · 소아 전용 평가 필요"
    if appl.get("pregnant"):
        return "임신 — ASCVD 등 일반 위험모델 미적용 · 산과 평가 필요"
    blocked = [k for k in ("ascvd", "ukpds", "ckd_epi") if not appl.get(k, {}).get("applicable")]
    if blocked:
        reasons = "; ".join(appl[k]["reason"] for k in blocked if appl[k]["reason"])
        return f"일부 모델 미적용: {reasons}"
    return None
