"""X4 알림 라우팅·에스컬레이션 디스패처.

설계(platform-expansion-v2-p2 §1): 선언 규칙(type glob×severity) → 채널 라우팅,
quiet_hours 뮤트(Alertmanager mute_time 시맨틱), dedup(Redis TTL), 에스컬레이션(미ACK).
전송은 Apprise(다채널). 규칙 0개 시 기존 단일 webhook 폴백(무영향).
★ 비PHI: 기존 _notify 집계 메시지 규약 재사용(식별자 본문 미포함).
"""
from __future__ import annotations

import fnmatch
import logging
from datetime import datetime, time, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .db import get_redis
from .log_scrub import scrub
from .models import AlertChannel, AlertDispatch, AlertRule

log = logging.getLogger("twin.alert_dispatch")


def _channel_url(db: Session, name: str) -> str | None:
    """채널명 → Apprise URL. DB target은 .env 참조키 → settings에서 실 URL 해석."""
    ch = db.get(AlertChannel, name)
    if ch is None or not ch.enabled:
        return None
    ref = ch.target
    # M4: secret deref 방지 — URL 스킴이면 직접 URL, TWIN_CH_ 참조키만 settings deref, 그 외 거부(None)
    if "://" in ref:
        return ref  # 직접 URL(관리자 등록·테스트)
    if ref.startswith("TWIN_CH_"):
        return getattr(settings, ref.lower(), None) or None  # 채널 네임스페이스만
    return None  # 임의 settings 속성(예: TWIN_API_KEY) deref 차단


def route(db: Session, alert: dict) -> list[AlertRule]:
    """알림에 매칭되는 활성 규칙들(전 규칙 발화 — 규칙별 dedup)."""
    rules = db.execute(select(AlertRule).where(AlertRule.enabled.is_(True))).scalars().all()
    out = []
    a_type, a_sev = str(alert.get("type", "")), str(alert.get("severity", ""))
    for r in rules:
        if not fnmatch.fnmatch(a_type, r.match_type or "*"):
            continue
        if (r.match_severity or "*") != "*" and r.match_severity != a_sev:
            continue
        out.append(r)
    return out


def _in_range(now_t: time, start: str, end: str) -> bool:
    s = time.fromisoformat(start)
    e = time.fromisoformat(end)
    if s <= e:
        return s <= now_t <= e
    return now_t >= s or now_t <= e   # 자정 넘김(22:00~07:00)


def is_muted(rule: AlertRule, alert: dict, now: datetime) -> bool:
    """quiet_hours ∩ now (except_severity 제외)."""
    qh = rule.quiet_hours or {}
    ranges = qh.get("ranges") or []
    if not ranges:
        return False
    if str(alert.get("severity")) in (qh.get("except_severity") or []):
        return False
    try:
        from zoneinfo import ZoneInfo
        tz = ZoneInfo(qh.get("tz") or settings.briefing_tz)
        now_t = now.astimezone(tz).time()
    except Exception:  # noqa: BLE001
        now_t = now.time()
    return any(_in_range(now_t, r[0], r[1]) for r in ranges if len(r) == 2)


def is_deduped(rule: AlertRule, alert_key: str) -> bool:
    """Redis twin:alert:sent:{rule}:{key} TTL=dedup_window — 윈도 내 재발송 억제."""
    r = get_redis()
    k = f"twin:alert:sent:{rule.id}:{alert_key}"
    if r.get(k):
        return True
    window = (rule.dedup_window_min or settings.alert_dedup_default_min) * 60
    r.set(k, "1", ex=window)
    return False


def _safe_text(alert: dict) -> tuple[str, str]:
    """비PHI 제목·본문 — 식별자 미노출, 유형·심각도·메시지(기존 규약)만.

    외부 채널로 나가므로 message의 환자 참조(Patient/{id}·UUID)를 스크럽(INV-NET-01·경계 상향은
    가명/집계만). 심각도·유형·위험 수치는 유지, 특정 환자는 트윈 앱(인증·감사)에서 확인.
    """
    sev = str(alert.get("severity", "")).upper()
    title = f"[메디컬 트윈] {sev} · {alert.get('type')}"
    body = scrub(str(alert.get("message", "")))
    return title, body


def _apprise_send(urls: list[str], title: str, body: str) -> bool:
    if not urls:
        return False
    try:
        import apprise
        ap = apprise.Apprise()
        for u in urls:
            ap.add(u)
        return bool(ap.notify(title=title, body=body))
    except Exception:  # noqa: BLE001
        log.warning("Apprise 전송 실패")
        return False


def _record(db: Session, alert: dict, rule_name: str | None, channels: list[str],
            result: str, escalated: bool = False) -> None:
    db.add(AlertDispatch(alert_key=alert.get("_key") or "", alert_type=alert.get("type"),
                         severity=alert.get("severity"), rule_name=rule_name,
                         channels=channels, result=result, escalated=escalated))


def dispatch(db: Session, alerts: list[dict]) -> dict:
    """신규/재발(isNew) 알림을 규칙 라우팅. 규칙 0개면 폴백 신호 반환."""
    from .alerts import alert_key as _ak
    rules_exist = db.execute(select(AlertRule.id).limit(1)).first() is not None
    stats = {"sent": 0, "muted": 0, "deduped": 0, "failed": 0, "fallback": not rules_exist}
    if not rules_exist:
        return stats   # 워커가 기존 _notify 폴백 수행
    now = datetime.now(timezone.utc)
    for a in alerts:
        if not a.get("isNew"):
            continue
        a["_key"] = _ak(a)
        for rule in route(db, a):
            if is_muted(rule, a, now):
                _record(db, a, rule.name, rule.channels or [], "muted")
                stats["muted"] += 1
                continue
            if is_deduped(rule, a["_key"]):
                _record(db, a, rule.name, rule.channels or [], "deduped")
                stats["deduped"] += 1
                continue
            # F3: audit_anomaly는 관리자 채널 화이트리스트로만 전송(actor uid=의료진 식별자)
            chans = list(rule.channels or [])
            if a.get("type") == "audit_anomaly":
                allow = {c.strip() for c in (settings.audit_anomaly_admin_channels or "").split(",") if c.strip()}
                chans = [c for c in chans if c in allow]
                if not chans:
                    _record(db, a, rule.name, rule.channels or [], "blocked_channel")
                    stats["blocked_channel"] = stats.get("blocked_channel", 0) + 1
                    continue
            urls = [u for c in chans if (u := _channel_url(db, c))]
            title, body = _safe_text(a)
            ok = _apprise_send(urls, title, body)
            _record(db, a, rule.name, chans, "sent" if ok else "failed")
            stats["sent" if ok else "failed"] += 1
    db.commit()
    return stats


def escalation_poll(db: Session) -> int:
    """미ACK & escalate_after_min 경과 알림 → escalate_channels 1회 재발송."""
    from .alerts import active_alerts
    now = datetime.now(timezone.utc)
    r = get_redis()
    n = 0
    rules = db.execute(select(AlertRule).where(AlertRule.enabled.is_(True),
                                               AlertRule.escalate_after_min.isnot(None))).scalars().all()
    for a in active_alerts(db):
        if a["status"] != "active" or not a.get("firstSeen"):
            continue
        first = datetime.fromisoformat(a["firstSeen"])
        if first.tzinfo is None:                      # sqlite 등 naive 반환 방어
            first = first.replace(tzinfo=timezone.utc)
        elapsed_min = (now - first).total_seconds() / 60
        from .alerts import alert_key as _ak
        akey = _ak({"type": a["type"], "target": a["target"]})
        for rule in rules:
            if not fnmatch.fnmatch(a["type"], rule.match_type or "*"):
                continue
            if (rule.match_severity or "*") != "*" and rule.match_severity != a["severity"]:
                continue
            if elapsed_min < rule.escalate_after_min:
                continue
            flag = f"twin:alert:escalated:{rule.id}:{akey}"
            if r.get(flag):
                continue
            urls = [u for c in (rule.escalate_channels or []) if (u := _channel_url(db, c))]
            title, body = _safe_text(a)
            ok = _apprise_send(urls, f"[에스컬레이션] {title}", body)   # L4: 실제 발송 결과로 기록
            r.set(flag, "1", ex=24 * 3600)
            _record(db, {"_key": akey, "type": a["type"], "severity": a["severity"]},
                    rule.name, rule.escalate_channels or [], "sent" if ok else "failed", escalated=True)
            n += 1
            # W.Channel 에스컬레이션 발신(설정 시) — alert별 1회(여러 룰 매칭 시 중복 방지)
            wflag = f"twin:alert:wch_escalated:{akey}"
            if not r.get(wflag):
                try:
                    from . import wchannel
                    if wchannel.notify_escalation({"type": a["type"], "severity": a["severity"]}):
                        r.set(wflag, "1", ex=24 * 3600)
                except Exception:  # noqa: BLE001
                    log.warning("W.Channel 에스컬레이션 실패")
    if n:
        db.commit()
    return n
