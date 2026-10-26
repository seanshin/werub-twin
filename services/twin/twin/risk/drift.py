"""모델 드리프트 탐지 (거버넌스 §5) — 분포 안정성 지표.

위험모델 입력(위험인자)·출력(위험점수) 분포가 시간에 따라 변하는지(드리프트) 감시.
표준 지표 PSI(Population Stability Index)·KS 통계. 탐지 *로직*은 데이터 무관하게 정확성
검증 가능(합성). 실 운영 가치는 종단 코호트 스냅샷 축적 시(워커 잡 게이트).

PSI 해석(업계 관례): <0.1 안정 · 0.1~0.25 중간 변화 · >0.25 유의 드리프트.
거버넌스: docs/02-design/risk-model-governance.md §5.
"""
from __future__ import annotations

import math

PSI_STABLE = 0.1
PSI_SIGNIFICANT = 0.25


def _bin_edges(values: list[float], bins: int) -> list[float]:
    lo, hi = min(values), max(values)
    if lo == hi:
        hi = lo + 1.0
    step = (hi - lo) / bins
    return [lo + i * step for i in range(bins + 1)]


def _hist(values: list[float], edges: list[float]) -> list[float]:
    n = len(values)
    counts = [0] * (len(edges) - 1)
    for v in values:
        # 마지막 빈은 닫힘
        idx = min(int((v - edges[0]) / (edges[1] - edges[0])), len(counts) - 1) if edges[1] != edges[0] else 0
        idx = max(0, min(idx, len(counts) - 1))
        counts[idx] += 1
    return [c / n if n else 0.0 for c in counts]


def psi(baseline: list[float], current: list[float], bins: int = 10, eps: float = 1e-4) -> float | None:
    """Population Stability Index. baseline 분포 대비 current 이동 정도.
    0=동일, 클수록 드리프트. 데이터 부족 시 None."""
    n_min = min(len(baseline), len(current))
    if n_min < bins:
        return None
    bins = max(2, min(bins, n_min // 10))    # 표본 적응(작은 표본 노이즈 방지)
    edges = _bin_edges(baseline, bins)
    b = _hist(baseline, edges)
    c = _hist(current, edges)
    total = 0.0
    for pb, pc in zip(b, c):
        pb = max(pb, eps)
        pc = max(pc, eps)
        total += (pc - pb) * math.log(pc / pb)
    return round(total, 4)


def psi_band(score: float | None) -> str | None:
    """PSI → 해석 밴드."""
    if score is None:
        return None
    if score < PSI_STABLE:
        return "stable"
    if score < PSI_SIGNIFICANT:
        return "moderate"
    return "significant"


def drift_report(baseline: dict[str, list[float]], current: dict[str, list[float]],
                 bins: int = 10) -> dict:
    """피처별 PSI 리포트. baseline/current: {feature: [values]}.
    반환: {feature: {psi, band}} + 유의 드리프트 피처 목록."""
    out: dict = {}
    flagged = []
    for feat, base_vals in baseline.items():
        cur_vals = current.get(feat)
        if not cur_vals:
            continue
        score = psi(base_vals, cur_vals, bins=bins)
        band = psi_band(score)
        out[feat] = {"psi": score, "band": band}
        if band == "significant":
            flagged.append(feat)
    return {"features": out, "drifted": flagged,
            "note": "PSI<0.1 안정·0.1~0.25 중간·>0.25 유의. 실 운영 스냅샷 축적 시 활성(§5 워커 게이트)."}
