"""성별 정규화 — ASCVD 계열 위험엔진 공용.

위험엔진은 성별 특이식이라 성별 불명 시 산출 금지(미상→남성 침묵 폴백은 오분류 위험).
명시적 male/female만 인정, 그 외(U·O·null·오타)는 None → 호출 엔진이 산출 보류.
"""
from __future__ import annotations


def normalize_sex(sex) -> str | None:
    """'M'|'F'|None. 명확한 male/female만 인정(미상 성별은 None — 침묵 남성 폴백 방지)."""
    if sex is None:
        return None
    s = str(sex).strip().upper()
    if s.startswith("F"):
        return "F"
    if s.startswith("M"):
        return "M"
    return None
