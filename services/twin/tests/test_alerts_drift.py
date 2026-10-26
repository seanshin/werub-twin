"""운영 폐루프 — 드리프트 알림 통합(drift-status 영속 → compute_alerts → active_alerts)."""
from datetime import datetime, timedelta, timezone

from twin.alerts import active_alerts, compute_alerts, compute_summary, reconcile_alerts
from twin.db import SessionLocal
from twin.models import Twin


def _set_drift(drifted, ts=None):
    ts = ts or datetime.now(timezone.utc).isoformat()
    with SessionLocal() as db:
        dr = db.get(Twin, "drift-status")
        state = {"drifted": drifted, "ts": ts, "rows": 1000, "status": "ok"}
        if dr is None:
            db.add(Twin(twin_id="drift-status", twin_type="drift", model="drift.v1",
                        name="risk drift", current_state=state, data_sources=["drift_monitor"], relations=[]))
        else:
            dr.current_state = state
        db.commit()


def test_drift_emits_model_drift_alert(client):
    """drifted + 신선 → compute_alerts가 model_drift 발행."""
    _set_drift(["riskScore"])
    with SessionLocal() as db:
        alerts = compute_alerts(db)
    md = [a for a in alerts if a["type"] == "model_drift"]
    assert len(md) == 1 and md[0]["severity"] == "medium"
    assert "riskScore" in md[0]["message"]


def test_no_drift_no_alert(client):
    """drifted 비면 model_drift 없음."""
    _set_drift([])
    with SessionLocal() as db:
        alerts = compute_alerts(db)
    assert not [a for a in alerts if a["type"] == "model_drift"]


def test_stale_drift_suppressed(client):
    """48h 초과 stale verdict → 발행 안 함(워커 중단 잔존 방지)."""
    old = (datetime.now(timezone.utc) - timedelta(hours=72)).isoformat()
    _set_drift(["riskScore"], ts=old)
    with SessionLocal() as db:
        alerts = compute_alerts(db)
    assert not [a for a in alerts if a["type"] == "model_drift"]


def test_drift_reconciles_into_active_alerts_and_resolves(client):
    """reconcile → active_alerts 노출, drift 해소 시 자동 resolved(라이프사이클)."""
    _set_drift(["riskScore"])
    with SessionLocal() as db:
        reconcile_alerts(db)
        act = active_alerts(db)
    assert any(a["type"] == "model_drift" for a in act)
    # 드리프트 해소 → reconcile가 자동 resolved
    _set_drift([])
    with SessionLocal() as db:
        reconcile_alerts(db)
        act = active_alerts(db)
    assert not any(a["type"] == "model_drift" for a in act)


def test_summary_drift_features_count(client):
    _set_drift(["riskScore", "readmissionRisk"])
    with SessionLocal() as db:
        s = compute_summary(db)
    assert s["drift_features"] == 2


# ── LLM 모델 교체 감지(요청 ③) — [표8-1] 변경 인지가 규제 요건 ──────────────────
def _set_llm(status, ts=None, **extra):
    ts = ts or datetime.now(timezone.utc).isoformat()
    with SessionLocal() as db:
        row = db.get(Twin, "llm-model-status")
        state = {"status": status, "model": "qwen2.5:7b", "engine": "ollama/0.30.11", "ts": ts, **extra}
        if row is None:
            db.add(Twin(twin_id="llm-model-status", twin_type="drift", model="llm-model.v1",
                        name="LLM model pin", current_state=state,
                        data_sources=["ai:/api/models/routing"], relations=[]))
        else:
            row.current_state = state
        db.commit()


def test_llm_drift_emits_alert(client):
    """digest 불일치(drift) + 신선 → llm_model_drift 발행(교체 인지)."""
    _set_llm("drift", expected="845dbda0ea48", live="DEADBEEF")
    with SessionLocal() as db:
        alerts = compute_alerts(db)
    a = [x for x in alerts if x["type"] == "llm_model_drift"]
    assert len(a) == 1 and a[0]["severity"] == "medium"
    assert "845dbda0ea48" in a[0]["message"] and "DEADBEEF" in a[0]["message"]


def test_llm_match_or_unknown_no_alert(client):
    """digest 일치(match)·확인 불가(unknown) → 알림 없음(오탐 방지)."""
    for st in ("match", "unknown"):
        _set_llm(st)
        with SessionLocal() as db:
            alerts = compute_alerts(db)
        assert not [x for x in alerts if x["type"] == "llm_model_drift"], st


def test_llm_stale_drift_suppressed(client):
    """48h 초과 stale → 발행 안 함(워커 중단 잔존 방지·위험 드리프트와 동일 가드)."""
    old = (datetime.now(timezone.utc) - timedelta(hours=72)).isoformat()
    _set_llm("drift", ts=old, expected="a", live="b")
    with SessionLocal() as db:
        alerts = compute_alerts(db)
    assert not [x for x in alerts if x["type"] == "llm_model_drift"]


def test_llm_drift_reconciles_and_resolves(client):
    """reconcile → active_alerts 노출, 모델 복귀(match) 시 자동 resolved."""
    _set_llm("drift", expected="a", live="b")
    with SessionLocal() as db:
        reconcile_alerts(db)
        assert any(x["type"] == "llm_model_drift" for x in active_alerts(db))
    _set_llm("match")
    with SessionLocal() as db:
        reconcile_alerts(db)
        assert not any(x["type"] == "llm_model_drift" for x in active_alerts(db))
