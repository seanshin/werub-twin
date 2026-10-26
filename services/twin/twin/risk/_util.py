"""위험엔진 공용 유틸 — 계산기 간 복붙 중복 제거(2026-09-03 리뷰 정리 트랙).

모델 아님(카탈로그 비대상 — 언더스코어 명명). 수치 의미는 각 계산기 정본 문서 참조.
"""
from __future__ import annotations

MGDL_TO_MMOL = 0.02586  # 콜레스테롤 mg/dL → mmol/L (PREVENT·SCORE2 계열 공통)


def clamp_pct(risk: float, digits: int = 1) -> float:
    """확률(0~1) → [0,1] 클램프 후 %(반올림). 계산기 5종 공통 마무리 단계."""
    return round(max(0.0, min(1.0, risk)) * 100, digits)
