"""NEWS2 — National Early Warning Score 2 (Royal College of Physicians, 2017).

임상 악화 조기경보 표준 점수(결정적 룩업 — 추정/학습 아님, 공개 표 그대로).
운영 트윈의 활력(twin_vitals)에서 산출. 7개 파라미터 전부 필요(부분=무효 집계).

출처: RCP NEWS2 (2017). 비진단·임상 보조(escalation 가이드).
"""
from __future__ import annotations

# 의식수준(ACVPU): Alert=정상, 그 외(Confusion/Voice/Pain/Unresponsive)=이상.
_ALERT = "A"


def _rr(v: float) -> int:
    if v <= 8:
        return 3
    if v <= 11:
        return 1
    if v <= 20:
        return 0
    if v <= 24:
        return 2
    return 3


def _spo2_scale1(v: float) -> int:
    if v >= 96:
        return 0
    if v >= 94:
        return 1
    if v >= 92:
        return 2
    return 3


def _air_or_oxygen(on_oxygen: bool) -> int:
    return 2 if on_oxygen else 0


def _sbp(v: float) -> int:
    if v <= 90:
        return 3
    if v <= 100:
        return 2
    if v <= 110:
        return 1
    if v <= 219:
        return 0
    return 3


def _pulse(v: float) -> int:
    if v <= 40:
        return 3
    if v <= 50:
        return 1
    if v <= 90:
        return 0
    if v <= 110:
        return 1
    if v <= 130:
        return 2
    return 3


def _temp(v: float) -> int:
    if v <= 35.0:
        return 3
    if v <= 36.0:
        return 1
    if v <= 38.0:
        return 0
    if v <= 39.0:
        return 1
    return 2


def _consciousness(acvpu: str) -> int:
    return 0 if str(acvpu).strip().upper().startswith(_ALERT) else 3


def news2_score(*, respiratory_rate=None, spo2=None, on_oxygen=False,
                systolic_bp=None, pulse=None, temperature=None,
                consciousness="A") -> dict:
    """NEWS2 집계. 7 파라미터 필수(누락 시 부분 — total None·missing 목록).
    spo2는 Scale 1(기본). 산소 보충 여부=on_oxygen. 반환: subscores·total·band·redFlag·missing.
    band: low(0–4)·medium(5–6 **또는 단일 파라미터 3점**)·high(≥7). ※ RCP 표준은 단일 3점을
    'low-medium'(병동 urgent review)로 두나, 본 구현은 이를 **보수적으로 medium=urgent로 상향**
    한다(안전측). 따라서 band는 {low, medium, high} 3값만 반환."""
    params = {
        "respiratory_rate": respiratory_rate, "spo2": spo2,
        "systolic_bp": systolic_bp, "pulse": pulse, "temperature": temperature,
    }
    missing = [k for k, v in params.items() if v is None]
    sub = {}
    if respiratory_rate is not None:
        sub["respiratory_rate"] = _rr(float(respiratory_rate))
    if spo2 is not None:
        sub["spo2"] = _spo2_scale1(float(spo2))
    sub["oxygen"] = _air_or_oxygen(bool(on_oxygen))
    if systolic_bp is not None:
        sub["systolic_bp"] = _sbp(float(systolic_bp))
    if pulse is not None:
        sub["pulse"] = _pulse(float(pulse))
    if temperature is not None:
        sub["temperature"] = _temp(float(temperature))
    sub["consciousness"] = _consciousness(consciousness)

    if missing:
        return {"total": None, "subscores": sub, "missing": missing,
                "band": None, "redFlag": None,
                "note": "NEWS2는 전 파라미터 필요 — 부분 집계 무효(임상 표준)"}

    total = sum(sub.values())
    red = any(v == 3 for v in sub.values())   # 단일 파라미터 3점 = red(개별 위험)
    if total >= 7:
        band = "high"          # 응급 — 긴급 평가
    elif total >= 5 or red:
        band = "medium"        # urgent — 의료진 즉시 검토(또는 단일 3점)
    else:
        band = "low"
    return {"total": total, "subscores": sub, "missing": [],
            "band": band, "redFlag": red,
            "note": "NEWS2 (RCP 2017) · 임상 보조 · 진단 아님"}
