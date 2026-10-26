"""X3 SSE 실시간 대시보드 — snapshot/update/ping 이벤트·접속상한·인증·비PHI.

※ httpx ASGI 전송은 무한 스트림을 버퍼링하므로(TestClient로 본문 수신 불가),
   이벤트 시퀀스는 StreamingResponse의 body_iterator를 직접 구동해 검증한다.
"""
import asyncio
import json


def _collect_until(monkeypatch, trigger_on_snapshot: bool, max_events: int = 6):
    """스트림 제너레이터 직접 구동 — snapshot 수신 시 버전키 증가(워커 시뮬) 옵션."""
    from twin.db import get_redis
    from twin.routers import stream as sm
    monkeypatch.setattr(sm, "POLL_SEC", 0.05)
    monkeypatch.setattr(sm, "PING_SEC", 0.15)
    monkeypatch.setattr(sm, "MAX_LIFETIME_SEC", 2.0)

    async def scenario():
        resp = await sm.dashboard_stream()
        assert resp.media_type == "text/event-stream"
        assert resp.headers["x-accel-buffering"] == "no"
        events = []
        async for chunk in resp.body_iterator:
            events.append(chunk)
            if chunk.startswith("event: snapshot") and trigger_on_snapshot:
                get_redis().incr("twin:events:ver")
            if any(c.startswith("event: update") for c in events) or len(events) >= max_events:
                break
        return events

    return asyncio.run(scenario())


def test_stream_requires_auth(client):
    assert client.get("/api/v1/stream/dashboard").status_code == 401


def test_stream_snapshot_then_update_non_phi(client, monkeypatch):
    events = _collect_until(monkeypatch, trigger_on_snapshot=True)
    assert events[0].startswith("event: snapshot")
    assert any(e.startswith("event: update") for e in events), "버전키 변경 후 update 미수신"
    for e in events:
        payload = e.split("data: ", 1)[1].strip()
        data = json.loads(payload)
        if e.startswith(("event: snapshot", "event: update")):
            assert "kpi" in data and "alerts" in data
        assert "patientRef" not in payload  # 비PHI 집계만


def test_stream_ping_when_idle(client, monkeypatch):
    events = _collect_until(monkeypatch, trigger_on_snapshot=False)
    assert events[0].startswith("event: snapshot")
    assert any(e.startswith("event: ping") for e in events), "무변경 keepalive ping 미수신"


def test_stream_max_clients_503(client, doctor_headers, monkeypatch):
    from twin.routers import stream as sm
    monkeypatch.setattr(sm, "_active_clients", sm.settings.stream_max_clients)
    r = client.get("/api/v1/stream/dashboard", headers=doctor_headers)
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "STREAM_BUSY"


def test_alert_ack_bumps_events(client, doctor_headers):
    """ack → 버전키 증가 → 구독 스트림이 다음 폴링에 반영."""
    from twin.db import SessionLocal, get_redis
    from twin.models import AlertState
    with SessionLocal() as db:
        db.add(AlertState(key="k1", type="bed_capacity", severity="medium", status="active"))
        db.commit()
    before = get_redis().get("twin:events:ver")
    assert client.post("/api/v1/alerts/k1/ack", headers=doctor_headers).status_code == 200
    assert get_redis().get("twin:events:ver") != before
