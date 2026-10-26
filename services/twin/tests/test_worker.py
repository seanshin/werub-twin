"""worker 스케줄 잡 — 오케스트레이션·예외격리(의존성 monkeypatch). 커버리지 하드닝."""
import twin.worker as W
from twin.db import SessionLocal
from twin.models import Twin


def test_scheduled_ingest_happy(client, monkeypatch):
    rec = {}
    monkeypatch.setattr(W, "ingest_beds", lambda: 3)
    monkeypatch.setattr(W, "ingest_equipment", lambda: 2)
    monkeypatch.setattr(W, "ingest_patients", lambda: 5)
    monkeypatch.setattr(W, "ingest_ops", lambda: 1)
    monkeypatch.setattr(W, "reconcile_alerts", lambda db: [])
    import twin.ingest_status as st
    monkeypatch.setattr(st, "set_status", lambda s: rec.update(s))
    W._scheduled_ingest()
    assert rec.get("ok") is True and rec.get("patients") == 5


def test_scheduled_ingest_failure_sets_not_ok(client, monkeypatch):
    rec = {}
    monkeypatch.setattr(W, "ingest_beds", lambda: (_ for _ in ()).throw(RuntimeError("boom")))
    import twin.ingest_status as st
    monkeypatch.setattr(st, "set_status", lambda s: rec.update(s))
    W._scheduled_ingest()                       # 예외 격리 — raise 안 함
    assert rec.get("ok") is False


def test_scheduled_audit_anomaly_disabled(client, monkeypatch):
    called = {"n": 0}
    monkeypatch.setattr(W.settings, "audit_anomaly_enabled", False)
    monkeypatch.setattr(W, "reconcile_alerts", lambda db: called.update(n=called["n"] + 1) or [])
    W._scheduled_audit_anomaly()
    assert called["n"] == 0                      # 비활성 → reconcile 미호출


def test_scheduled_audit_anomaly_dispatches(client, monkeypatch):
    monkeypatch.setattr(W.settings, "audit_anomaly_enabled", True)
    monkeypatch.setattr(W, "reconcile_alerts",
                        lambda db: [{"type": "audit_anomaly", "isNew": True, "severity": "high"}])
    import twin.alert_dispatch as ad
    sent = {"n": 0}
    monkeypatch.setattr(ad, "dispatch", lambda db, alerts: sent.update(n=len(alerts)) or {})
    W._scheduled_audit_anomaly()
    assert sent["n"] == 1


def test_scheduled_drift_persists_and_dispatches(client, monkeypatch):
    monkeypatch.setattr(W.settings, "drift_enabled", True)
    import twin.drift_monitor as dm
    monkeypatch.setattr(dm, "compute_drift",
                        lambda db, **k: {"drifted": ["riskScore"], "rows": 1000, "status": "ok"})
    import twin.alert_dispatch as ad
    sent = {"n": 0}
    monkeypatch.setattr(ad, "dispatch", lambda db, alerts: sent.update(n=len(alerts)) or {})
    W._scheduled_drift()
    # drift-status 영속 확인
    with SessionLocal() as db:
        dr = db.get(Twin, "drift-status")
        assert dr is not None and dr.current_state["drifted"] == ["riskScore"]
    assert sent["n"] == 1                        # model_drift dispatch


def test_scheduled_drift_disabled_noop(client, monkeypatch):
    monkeypatch.setattr(W.settings, "drift_enabled", False)
    W._scheduled_drift()                         # no-op·no raise
    with SessionLocal() as db:
        assert db.get(Twin, "drift-status") is None


def test_scheduled_escalation_runs(client, monkeypatch):
    import twin.alert_dispatch as ad
    monkeypatch.setattr(ad, "escalation_poll", lambda db: 2)
    W._scheduled_escalation()                    # 예외 없이 수행
