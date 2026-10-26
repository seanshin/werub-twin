"""헬스/연동 상태 + 인제스트 신선도 — health·health/deps·ingest_status 커버리지."""
from datetime import datetime, timedelta, timezone


def test_health_public_ok(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "service": "twin"}


def test_health_deps_requires_api_key(client):
    assert client.get("/health/deps").status_code == 401     # 보호 라우트


def test_health_deps_aggregates(client, admin_headers, monkeypatch):
    """db/redis(실 sqlite·fakeredis) + 외부 ping(mock) 집계·all_ok·circuits·ingest."""
    from twin.clients.ai import AIClient
    from twin.clients.his import HISClient
    from twin.clients.orthanc import OrthancClient
    monkeypatch.setattr(HISClient, "ping", lambda self: True)
    monkeypatch.setattr(OrthancClient, "ping", lambda self: False)   # 하나 실패 → all_ok False
    monkeypatch.setattr(AIClient, "ping", lambda self: True)
    r = client.get("/health/deps", headers=admin_headers)
    assert r.status_code == 200
    body = r.json()
    deps = body["data"]
    assert deps["db"] is True and deps["redis"] is True             # 실 연결
    assert deps["his"] is True and deps["pacs"] is False and deps["ai"] is True
    assert body["meta"]["all_ok"] is False                          # pacs False 반영
    assert "circuits" in body["meta"] and "ingest" in body["meta"]


def test_ingest_status_roundtrip_and_age(client):
    from twin.ingest_status import age_seconds, get_status, set_status
    assert get_status() is None                                     # 초기 미설정
    assert age_seconds() is None
    now = datetime.now(timezone.utc).isoformat()
    set_status({"ts": now, "ok": True, "beds": 3})
    st = get_status()
    assert st["ok"] is True and st["beds"] == 3
    age = age_seconds()
    assert age is not None and age >= 0


def test_ingest_status_age_naive_ts(client):
    """tz 없는 ts(sqlite 등)도 UTC 가정으로 age 산출."""
    from twin.ingest_status import age_seconds, set_status
    naive = (datetime.now(timezone.utc) - timedelta(seconds=120)).replace(tzinfo=None).isoformat()
    set_status({"ts": naive, "ok": True})
    age = age_seconds()
    assert age is not None and age >= 100


def test_ingest_status_age_bad_ts_none(client):
    from twin.ingest_status import age_seconds, set_status
    set_status({"ts": "not-a-date", "ok": True})
    assert age_seconds() is None                                    # 파싱 실패 → None
    set_status({"ok": True})                                        # ts 키 없음
    assert age_seconds() is None
