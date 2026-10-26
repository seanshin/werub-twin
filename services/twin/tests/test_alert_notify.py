"""알림 webhook 개선 테스트 — 신규/재발만 발송(중복 억제) · Slack 호환 · 비PHI."""
from sqlalchemy import delete

from twin import models
from twin.alerts import reconcile_alerts
from twin.db import Base, SessionLocal, engine


def _fresh_db():
    Base.metadata.create_all(engine)
    db = SessionLocal()
    db.execute(delete(models.AlertState))
    db.commit()
    return db


def test_reconcile_marks_new_then_not():
    db = _fresh_db()
    a = [{"type": "icu_news2", "target": "bed-1", "severity": "high", "message": "x"}]
    r1 = reconcile_alerts(db, [dict(a[0])])
    assert r1[0]["isNew"] is True                      # 최초 = 신규
    r2 = reconcile_alerts(db, [dict(a[0])])
    assert r2[0]["isNew"] is False                     # 재평가 = 중복(미발송)
    db.close()


def test_reconcile_refire_is_new():
    db = _fresh_db()
    a = {"type": "er_level", "target": "er", "severity": "high", "message": "x"}
    reconcile_alerts(db, [dict(a)])                     # active
    reconcile_alerts(db, [])                            # 사라짐 → 자동 resolved
    r = reconcile_alerts(db, [dict(a)])                 # 재발
    assert r[0]["isNew"] is True
    db.close()


def test_notify_only_new_and_slack_text(monkeypatch):
    from twin import worker
    from twin.config import settings
    monkeypatch.setattr(settings, "twin_alert_webhook", "http://hook")
    sent = {}
    import httpx
    monkeypatch.setattr(httpx, "post",
                        lambda url, json, timeout: sent.update(payload=json))
    worker._notify([{"severity": "high", "type": "icu_news2", "isNew": True},
                    {"severity": "high", "type": "bed_capacity", "isNew": False}])
    assert sent["payload"]["count"] == 1                # 신규 1건만
    assert "text" in sent["payload"] and "🔔" in sent["payload"]["text"]   # Slack 렌더
    # 비PHI: payload에 식별자 없음(by_type=severity:type 집계만)
    assert all(":" in k for k in sent["payload"]["by_type"])


def test_notify_skips_when_no_new(monkeypatch):
    from twin import worker
    from twin.config import settings
    monkeypatch.setattr(settings, "twin_alert_webhook", "http://hook")
    called = {"n": 0}
    import httpx
    monkeypatch.setattr(httpx, "post", lambda *a, **k: called.update(n=called["n"] + 1))
    worker._notify([{"severity": "high", "type": "x", "isNew": False}])
    assert called["n"] == 0                             # 신규 없음 → 미발송


def test_notify_disabled_without_webhook(monkeypatch):
    from twin import worker
    from twin.config import settings
    monkeypatch.setattr(settings, "twin_alert_webhook", "")
    import httpx
    monkeypatch.setattr(httpx, "post", lambda *a, **k: (_ for _ in ()).throw(AssertionError("불가")))
    worker._notify([{"severity": "high", "type": "x", "isNew": True}])   # 예외 없어야 함
