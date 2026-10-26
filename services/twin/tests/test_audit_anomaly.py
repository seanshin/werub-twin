"""X9 감사 이상탐지 — 3패턴·화이트리스트·알림·관리자 채널 강제(F3)·비PHI·오탐0."""
import json
from datetime import datetime, timedelta, timezone


def _seed_audit(rows):
    from twin.db import SessionLocal
    from twin.models import AuditLog
    with SessionLocal() as db:
        for uid, resource, ts in rows:
            db.add(AuditLog(actor_uid=uid, actor_role="doctor", action="PHI_ACCESS",
                            resource=resource, endpoint="clinical", ts=ts))
        db.commit()


def test_detect_burst(client):
    from twin.audit_anomaly import detect
    from twin.db import SessionLocal
    now = datetime.now(timezone.utc)
    # actor 'dr.x' 25명 distinct 환자 5분내 → burst(임계 20)
    _seed_audit([("dr.x", f"Patient/p{i}", now - timedelta(minutes=2)) for i in range(25)])
    with SessionLocal() as db:
        res = detect(db, now=now)
    burst = [r for r in res if r["pattern"] == "burst" and r["actor"] == "dr.x"]
    assert burst and burst[0]["count"] == 25


def test_detect_volume(client):
    from twin.audit_anomaly import detect
    from twin.db import SessionLocal
    now = datetime.now(timezone.utc)
    # 같은 환자 120회 접근(distinct는 1이지만 volume 초과)
    _seed_audit([("dr.v", "Patient/same", now - timedelta(minutes=1)) for _ in range(120)])
    with SessionLocal() as db:
        res = detect(db, now=now)
    vol = [r for r in res if r["pattern"] == "volume" and r["actor"] == "dr.v"]
    assert vol and vol[0]["count"] == 120


def test_detect_offhours(client, monkeypatch):
    from twin import audit_anomaly as aa
    from twin.audit_anomaly import detect
    from twin.db import SessionLocal
    # 고정 시각으로 결정화(벽시계 무관) — now=정오, 심야 02시 시드(같은 날, 24h 윈도 내·quiet 윈도)
    monkeypatch.setattr(aa.settings, "audit_quiet_tz", "UTC")
    now = datetime(2026, 6, 11, 12, 0, tzinfo=timezone.utc)
    night = now.replace(hour=2, minute=0)  # 같은 날 02:00 — now−24h 이후, [22,7) quiet 내
    _seed_audit([("dr.n", f"Patient/p{i}", night) for i in range(20)])
    with SessionLocal() as db:
        res = detect(db, now=now)
    off = [r for r in res if r["pattern"] == "offhours" and r["actor"] == "dr.n"]
    assert off and off[0]["count"] == 20


def test_whitelist_suppresses(client, monkeypatch):
    from twin import audit_anomaly as aa
    from twin.audit_anomaly import detect
    from twin.db import SessionLocal
    monkeypatch.setattr(aa.settings, "audit_anomaly_whitelist", "svc.batch")
    now = datetime.now(timezone.utc)
    _seed_audit([("svc.batch", f"Patient/p{i}", now - timedelta(minutes=1)) for i in range(30)])
    with SessionLocal() as db:
        res = detect(db, now=now)
    assert not [r for r in res if r["actor"] == "svc.batch"]


def test_normal_traffic_no_anomaly(client):
    from twin.audit_anomaly import detect
    from twin.db import SessionLocal
    now = datetime.now(timezone.utc)
    _seed_audit([("dr.ok", f"Patient/p{i}", now - timedelta(minutes=1)) for i in range(5)])
    with SessionLocal() as db:
        assert detect(db, now=now) == []


def test_anomaly_alert_and_non_phi(client, admin_headers):
    from twin.alerts import compute_alerts
    from twin.db import SessionLocal
    now = datetime.now(timezone.utc)
    _seed_audit([("dr.bad", f"Patient/secret{i}", now - timedelta(minutes=1)) for i in range(25)])
    with SessionLocal() as db:
        alerts = compute_alerts(db)
    an = [a for a in alerts if a["type"] == "audit_anomaly"]
    assert an
    raw = json.dumps(an)
    assert "Patient/secret" not in raw  # resource 본문 미포함
    # 관리자 API
    r = client.get("/api/v1/audit/anomalies", headers=admin_headers)
    assert r.status_code == 200 and r.json()["meta"]["count"] >= 1
    assert client.get("/api/v1/audit/anomalies",
                      headers={"X-API-Key": "test-key", "X-Twin-Role": "doctor"}).status_code == 403


def test_admin_channel_enforcement(client, admin_headers, monkeypatch):
    """F3: audit_anomaly는 admin 채널 화이트리스트로만 전송, 그 외 blocked_channel."""
    from twin import alert_dispatch as ad
    monkeypatch.setattr(ad, "_apprise_send", lambda *a: True)
    # 규칙: 모든 알림 → 일반 채널 'pub'. audit_anomaly_admin_channels는 비움 → 차단
    client.post("/api/v1/alert-rules", headers=admin_headers,
                json={"name": "all", "match_type": "*", "channels": ["pub"]})
    from twin.db import SessionLocal
    from twin.models import AlertChannel
    with SessionLocal() as db:
        db.add(AlertChannel(name="pub", target="json://x"))
        db.commit()
        stats = ad.dispatch(db, [{"isNew": True, "type": "audit_anomaly", "severity": "high",
                                  "target": "actor:dr.x:burst", "message": "감사 이상"}])
    assert stats.get("blocked_channel") == 1 and stats["sent"] == 0
