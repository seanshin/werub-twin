"""X9 감사 이상탐지 — audit_logs 시간윈도 규칙 분석(ML 불요).

설계(platform-expansion-v2-p3 §1): 3패턴(burst·volume·offhours) 임계 초과 actor 탐지.
★ 비PHI: distinct resource 카운트는 DB 집계(func.count distinct)만 — resource 문자열을
   알림/로그/메트릭 경로로 materialize 하지 않음(actor·카운트만 반환). 화이트리스트 오탐 억제.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import settings
from .models import AuditLog


def _whitelist() -> set[str]:
    return {a.strip() for a in (settings.audit_anomaly_whitelist or "").split(",") if a.strip()}


def detect(db: Session, now: datetime | None = None) -> list[dict]:
    """이상 actor 후보 — {actor, pattern, count, window}. resource 본문 미포함."""
    if not settings.audit_anomaly_enabled:
        return []
    now = now or datetime.now(timezone.utc)
    wl = _whitelist()
    out: list[dict] = []

    # P1 burst: 윈도 내 distinct resource > 임계
    bwin = now - timedelta(minutes=settings.audit_burst_window_min)
    rows = db.execute(
        select(AuditLog.actor_uid, func.count(func.distinct(AuditLog.resource)))
        .where(AuditLog.action == "PHI_ACCESS", AuditLog.ts >= bwin)
        .group_by(AuditLog.actor_uid)
    ).all()
    for uid, distinct_cnt in rows:
        if uid and uid not in wl and uid != "unknown" and distinct_cnt > settings.audit_burst_distinct:
            out.append({"actor": uid, "pattern": "burst", "count": int(distinct_cnt),
                        "window": f"{settings.audit_burst_window_min}min"})

    # P2 volume: 윈도 내 총 접근 > 임계
    vrows = db.execute(
        select(AuditLog.actor_uid, func.count(AuditLog.id))
        .where(AuditLog.action == "PHI_ACCESS", AuditLog.ts >= bwin)
        .group_by(AuditLog.actor_uid)
    ).all()
    for uid, total in vrows:
        if uid and uid not in wl and uid != "unknown" and total > settings.audit_volume_threshold:
            out.append({"actor": uid, "pattern": "volume", "count": int(total),
                        "window": f"{settings.audit_burst_window_min}min"})

    # P3 offhours: 심야 접근 > 임계 (최근 24h)
    try:
        from zoneinfo import ZoneInfo
        tz = ZoneInfo(settings.audit_quiet_tz)
    except Exception:  # noqa: BLE001
        tz = timezone.utc
    day_ago = now - timedelta(hours=24)
    off: dict[str, int] = {}
    for log in db.execute(
        select(AuditLog.actor_uid, AuditLog.ts)
        .where(AuditLog.action == "PHI_ACCESS", AuditLog.ts >= day_ago)
    ).all():
        uid, ts = log
        if not uid or uid in wl or uid == "unknown":
            continue
        h = (ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)).astimezone(tz).hour
        qs, qe = settings.audit_quiet_start, settings.audit_quiet_end
        is_quiet = (h >= qs or h < qe) if qs > qe else (qs <= h < qe)
        if is_quiet:
            off[uid] = off.get(uid, 0) + 1
    for uid, cnt in off.items():
        if cnt > settings.audit_offhours_threshold:
            out.append({"actor": uid, "pattern": "offhours", "count": cnt, "window": "24h"})
    return out
