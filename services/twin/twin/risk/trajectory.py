"""X2 환자 위험 궤적 감지 — twin_states 파생 riskScore 시계열의 악화 기울기.

설계(platform-expansion-v2 §2): 24h 윈도 최소제곱 기울기 + EWMA 변화.
원천은 적응 게이트를 이미 경유한 비PHI 파생 riskScore — 추가 PHI 접근 없음.
미적용 코호트(소아 등)는 riskScore 미산출(null) → 유효 포인트 부족으로 사유 표준화 제외.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import TwinState

NOT_APPLICABLE = "not_applicable_or_insufficient"


def compute_trajectory(points: list[tuple[datetime, float | None]],
                       min_points: int | None = None,
                       slope_threshold: float | None = None) -> dict | None:
    """(ts, riskScore) 시계열 → 궤적. 유효 포인트 부족 시 None (사유=NOT_APPLICABLE)."""
    min_points = min_points or settings.traj_min_points
    slope_threshold = slope_threshold or settings.traj_slope_threshold
    valid = [(ts, float(v)) for ts, v in points if v is not None]
    if len(valid) < min_points:
        return None
    t0 = valid[0][0]
    x = np.array([(ts - t0).total_seconds() / 86400 for ts, _ in valid])
    y = np.array([v for _, v in valid])
    slope = float(np.polyfit(x, y, 1)[0]) if float(np.ptp(x)) > 0 else 0.0
    ewma = y[0]
    prev = ewma
    for v in y[1:]:
        prev = ewma
        ewma = 0.3 * v + 0.7 * ewma
    current = float(y[-1])
    deteriorating = slope >= slope_threshold
    severity = None
    if slope >= 2 * slope_threshold or (deteriorating and current >= 0.5):
        severity = "high"
    elif deteriorating:
        severity = "medium"
    return {"slopePerDay": round(slope, 4), "current": round(current, 4),
            "ewmaDelta": round(float(ewma - prev), 4),
            "deteriorating": deteriorating, "severity": severity,
            "windowHours": settings.traj_window_hours, "points": len(valid)}


def patient_trajectories(db: Session, twin_ids: list[str],
                         now: datetime | None = None) -> dict[str, dict]:
    """전 환자 트윈의 최근 윈도 states 단일 쿼리 → twin별 궤적. 산출 불가 트윈은 미포함."""
    if not twin_ids:
        return {}
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=settings.traj_window_hours)
    # 핫패스(worklist·overview 등 4곳) — 풀 ORM 엔티티 하이드레이션 대신 필요한 3컬럼만 로드.
    rows = db.execute(select(TwinState.twin_id, TwinState.ts, TwinState.state)
                      .where(TwinState.twin_id.in_(twin_ids), TwinState.ts >= cutoff)
                      .order_by(TwinState.ts)
                      .limit(len(twin_ids) * 1500)).all()
    by_twin: dict[str, list[tuple[datetime, float | None]]] = {}
    for r in rows:
        ts = r.ts if r.ts.tzinfo else r.ts.replace(tzinfo=timezone.utc)
        by_twin.setdefault(r.twin_id, []).append((ts, (r.state or {}).get("riskScore")))
    out: dict[str, dict] = {}
    for tid, pts in by_twin.items():
        traj = compute_trajectory(pts)
        if traj is not None:
            out[tid] = traj
    return out
