"""위험모델 검증 수준 레지스트리 (거버넌스 §7).

임상의가 모델별 신뢰수준을 알 수 있도록 검증 3단계를 출력에 표기:
구현 정확도(공인식 재현) → 임상 타당도(불변식·코호트) → 예후 정확도(예측 vs 실관측).
거버넌스: docs/02-design/risk-model-governance.md §7 · 추적성: iec62304-traceability S1.
"""
from __future__ import annotations

# stages 값: True=검증 완료, False=미검증/게이트, None=비해당(추정기 등).
_MODEL_INFO: dict[str, dict] = {
    "PREVENT": {
        "label": "AHA PREVENT (2023)",
        "stages": {"implementation": True, "clinical": True, "prognostic": False},
        "note": "구현·임상타당도 검증(참조 vignette 교차검증). 예후 검증 진행중(결과 데이터 게이트).",
    },
    "PCE": {
        "label": "ACC/AHA PCE (2013)",
        "stages": {"implementation": True, "clinical": True, "prognostic": False},
        "note": "구현·타당도 검증(교과서 앵커). ⚠ 한국인 과대예측 보정주의 · 예후 미검증 · PREVENT 권장.",
    },
    "K-CVD": {
        "label": "K-CVD (2023, 한국)",
        "stages": {"implementation": True, "clinical": True, "prognostic": False},
        "note": "구현·임상타당도 검증(worked-example 남2.51%/여1.48% 재현·한국인 인구적합). 예후 자체검증 진행중(결과 데이터 게이트).",
    },
    "SCORE2-AP": {
        "label": "SCORE2 Asia-Pacific (2025)",
        "stages": {"implementation": True, "clinical": True, "prognostic": False},
        "note": "구현 검증(worked-example 50M·Low→10.3% 정확 재현) · 범아시아 외부검증(한국 NHIS 포함). "
                "비당뇨 스크리닝 대상. 예후 자체검증 진행중(결과 데이터 게이트).",
    },
    "UKPDS56": {
        "label": "UKPDS 56 (2001, T2DM)",
        "stages": {"implementation": True, "clinical": True, "prognostic": False},
        "note": "구현·타당도 검증 · 구식(2001) — SCORE2-Diabetes 대체 후보.",
    },
    "CKD-EPI": {
        "label": "CKD-EPI 2021 eGFR",
        "stages": {"implementation": True, "clinical": True, "prognostic": None},
        "note": "표준 추정식(예측 모델 아님 — 측정 GFR 대비 검증은 별도).",
    },
}


def validation(model: str) -> dict | None:
    """모델 검증 요약: {label, level, stages, note}. level∈{검증,부분,게이트,비해당}."""
    info = _MODEL_INFO.get(model)
    if not info:
        return None
    s = info["stages"]
    if not s.get("implementation"):
        level = "게이트"
    elif s.get("clinical"):
        level = "검증"          # 구현+타당도(예후는 데이터 게이트라 별도)
    else:
        level = "부분"
    return {"label": info["label"], "level": level, "stages": s, "note": info["note"]}


def summary(models: list[str]) -> dict:
    """여러 모델의 검증 요약 묶음(None 제외)."""
    return {m: v for m in models if (v := validation(m)) is not None}
