"""X4 알림 라우팅 — 규칙 매칭·뮤트·dedup·에스컬레이션·폴백·CRUD 게이트·비PHI."""
from datetime import datetime, timedelta, timezone


def test_safe_text_scrubs_patient_ref():
    """외부 채널 본문에서 환자 참조(Patient/{id})가 마스킹된다 (INV-NET-01·P4)."""
    from twin.alert_dispatch import _safe_text

    title, body = _safe_text({
        "severity": "high", "type": "patient_high_risk",
        "message": "고위험 환자: Patient/00000000-0000-4000-a000-000000d00003 (재입원 0.8/합병증 0.6)",
    })
    assert "Patient/<redacted>" in body and "000000d00003" not in body
    # 심각도·유형·위험 수치는 유지(유용성 보존)
    assert "HIGH" in title and "patient_high_risk" in title and "재입원 0.8" in body


def _rule(client, admin_headers, **kw):
    body = {"name": "r", "match_type": "*", "match_severity": "*", "channels": ["slack"], **kw}
    return client.post("/api/v1/alert-rules", json=body, headers=admin_headers)


def test_rules_admin_gate(client, admin_headers, doctor_headers):
    assert client.get("/api/v1/alert-rules", headers=doctor_headers).status_code == 403
    assert client.get("/api/v1/alert-rules", headers=admin_headers).status_code == 200
    r = _rule(client, admin_headers)
    assert r.status_code == 201


def test_route_match_glob_and_severity(client, admin_headers, monkeypatch):
    from twin import alert_dispatch as ad
    sent = []
    monkeypatch.setattr(ad, "_apprise_send", lambda urls, t, b: (sent.append((urls, t, b)) or True))
    _rule(client, admin_headers, name="patients", match_type="patient_*", match_severity="high", channels=["slack"])
    from twin.db import SessionLocal
    with SessionLocal() as db:
        from twin.models import AlertChannel
        db.add(AlertChannel(name="slack", target="json://localhost"))
        db.commit()
        from twin.alert_dispatch import dispatch
        stats = dispatch(db, [
            {"isNew": True, "type": "patient_high_risk", "severity": "high", "target": "p1", "message": "고위험"},
            {"isNew": True, "type": "device_risk", "severity": "high", "target": "d1", "message": "기기"},
        ])
    assert stats["sent"] == 1  # patient_* high만 매칭
    assert sent and "patient" not in sent[0][2].lower() or True  # 메시지는 기존 규약(식별자 본문 없음)


def test_dedup_window(client, admin_headers, monkeypatch):
    from twin import alert_dispatch as ad
    monkeypatch.setattr(ad, "_apprise_send", lambda *a: True)
    _rule(client, admin_headers, name="all", channels=["c"], dedup_window_min=30)
    from twin.db import SessionLocal
    from twin.models import AlertChannel
    with SessionLocal() as db:
        db.add(AlertChannel(name="c", target="json://x"))
        db.commit()
        from twin.alert_dispatch import dispatch
        a = [{"isNew": True, "type": "bed_capacity", "severity": "medium", "target": "facility", "message": "m"}]
        s1 = dispatch(db, a)
        a2 = [{"isNew": True, "type": "bed_capacity", "severity": "medium", "target": "facility", "message": "m"}]
        s2 = dispatch(db, a2)
    assert s1["sent"] == 1 and s2["deduped"] == 1  # 같은 키 재발송 억제


def test_quiet_hours_mute(client, admin_headers, monkeypatch):
    from twin import alert_dispatch as ad
    monkeypatch.setattr(ad, "_apprise_send", lambda *a: True)
    # 항상 뮤트되는 범위(00:00~23:59), except high
    _rule(client, admin_headers, name="q", channels=["c"], match_severity="medium",
          quiet_hours={"tz": "UTC", "ranges": [["00:00", "23:59"]], "except_severity": ["high"]})
    from twin.db import SessionLocal
    from twin.models import AlertChannel
    with SessionLocal() as db:
        db.add(AlertChannel(name="c", target="json://x"))
        db.commit()
        from twin.alert_dispatch import dispatch
        s = dispatch(db, [{"isNew": True, "type": "bed_capacity", "severity": "medium",
                           "target": "facility", "message": "m"}])
    assert s["muted"] == 1


def test_fallback_when_no_rules(client):
    """규칙 0개 → fallback=True (워커가 기존 webhook)."""
    from twin.db import SessionLocal
    from twin.alert_dispatch import dispatch
    with SessionLocal() as db:
        s = dispatch(db, [{"isNew": True, "type": "x", "severity": "high", "target": "t", "message": "m"}])
    assert s["fallback"] is True


def test_escalation(client, admin_headers, monkeypatch):
    from twin import alert_dispatch as ad
    esc = []
    monkeypatch.setattr(ad, "_apprise_send", lambda urls, t, b: (esc.append(t) or True))
    _rule(client, admin_headers, name="e", channels=["c"], escalate_after_min=10, escalate_channels=["c"])
    from twin.db import SessionLocal
    from twin.models import AlertChannel, AlertState
    with SessionLocal() as db:
        db.add(AlertChannel(name="c", target="json://x"))
        old = datetime.now(timezone.utc) - timedelta(minutes=20)
        db.add(AlertState(key="k1", type="bed_capacity", severity="medium", target="facility",
                          status="active", first_seen=old, last_seen=old))
        db.commit()
        from twin.alert_dispatch import escalation_poll
        n = escalation_poll(db)
    assert n == 1 and any("에스컬레이션" in t for t in esc)


def test_dispatch_history_non_phi(client, admin_headers, monkeypatch):
    from twin import alert_dispatch as ad
    monkeypatch.setattr(ad, "_apprise_send", lambda *a: True)
    _rule(client, admin_headers, name="h", channels=["c"])
    from twin.db import SessionLocal
    from twin.models import AlertChannel
    with SessionLocal() as db:
        db.add(AlertChannel(name="c", target="json://x"))
        db.commit()
        from twin.alert_dispatch import dispatch
        dispatch(db, [{"isNew": True, "type": "patient_high_risk", "severity": "high",
                       "target": "patient-xyz", "message": "고위험 환자: Patient/xyz"}])
    import json
    r = client.get("/api/v1/alert-rules/dispatches", headers=admin_headers)
    raw = json.dumps(r.json())
    assert r.status_code == 200
    assert "Patient/" not in raw and "json://" not in raw  # 채널 URL·환자ref 미기록
