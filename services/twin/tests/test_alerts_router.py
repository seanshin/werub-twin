"""알림 라이프사이클 라우터 — list·ack·resolve·404·refresh 재동기화. require_api_key 게이트."""
from datetime import datetime, timezone


def _seed(key="kx", type_="er_critical", severity="high"):
    from twin.db import SessionLocal
    from twin.models import AlertState
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        db.add(AlertState(key=key, type=type_, severity=severity, target="emergency",
                          status="active", message="x", first_seen=now, last_seen=now))
        db.commit()


def test_alerts_requires_api_key(client):
    assert client.get("/api/v1/alerts").status_code == 401


def test_list_ack_resolve_lifecycle(client, doctor_headers):
    _seed()
    r = client.get("/api/v1/alerts", headers=doctor_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["meta"] == {"count": 1, "high": 1, "acked": 0}
    assert body["data"][0]["key"] == "kx"

    # ack — X-Twin-User(dr.kim) 기록
    a = client.post("/api/v1/alerts/kx/ack", headers=doctor_headers)
    assert a.status_code == 200
    assert a.json()["data"] == {"key": "kx", "status": "acked", "ackedBy": "dr.kim"}
    assert client.get("/api/v1/alerts", headers=doctor_headers).json()["meta"]["acked"] == 1

    # resolve — 이후 active 목록에서 제외
    rs = client.post("/api/v1/alerts/kx/resolve", headers=doctor_headers)
    assert rs.status_code == 200 and rs.json()["data"]["status"] == "resolved"
    assert client.get("/api/v1/alerts", headers=doctor_headers).json()["meta"]["count"] == 0


def test_ack_resolve_not_found_404(client, doctor_headers):
    assert client.post("/api/v1/alerts/nope/ack", headers=doctor_headers).status_code == 404
    r = client.post("/api/v1/alerts/nope/resolve", headers=doctor_headers)
    assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"


def test_list_refresh_reconciles_stale(client, doctor_headers):
    """refresh=true → reconcile. twins 비어 재계산 0건 → 기존 active 자동 해소."""
    _seed(key="stale")
    r = client.get("/api/v1/alerts?refresh=true", headers=doctor_headers)
    assert r.status_code == 200
    assert r.json()["meta"]["count"] == 0          # 재동기화로 stale 해소


def test_compute_alerts_cached_identity(client, monkeypatch):
    """B2: compute_alerts_cached — TTL 내 동일 객체(캐시) / ttl<=0 무캐시(매번 재계산)."""
    from twin import alerts, cache
    from twin.config import settings
    from twin.db import SessionLocal
    cache._store.clear()
    with SessionLocal() as db:
        a1 = alerts.compute_alerts_cached(db)
        a2 = alerts.compute_alerts_cached(db)
    assert a2 is a1                                  # TTL 내 캐시 재사용(동일 객체)

    monkeypatch.setattr(settings, "alerts_cache_ttl", 0)
    cache._store.clear()
    with SessionLocal() as db:
        b1 = alerts.compute_alerts_cached(db)
        b2 = alerts.compute_alerts_cached(db)
    assert b1 is not b2                              # 무캐시 → 매번 재계산(부수효과 경로 안전)


def test_compute_summary_cached_identity(client, monkeypatch):
    """/metrics 전용 compute_summary 단기 캐시 — TTL 내 동일 객체 / ttl0 무캐시(스트림은 미사용·fresh)."""
    from twin import alerts, cache
    from twin.config import settings
    from twin.db import SessionLocal
    cache._store.clear()
    with SessionLocal() as db:
        a1 = alerts.compute_summary_cached(db)
        a2 = alerts.compute_summary_cached(db)
    assert a2 is a1
    monkeypatch.setattr(settings, "summary_cache_ttl", 0)
    cache._store.clear()
    with SessionLocal() as db:
        assert alerts.compute_summary_cached(db) is not alerts.compute_summary_cached(db)


def test_ack_requires_identity(client):
    """결함 수정 — 신원(x_twin_user) 없는 ack는 403(익명 무인가 차단). API키만으로 불가."""
    from twin.config import settings
    # API 키만·신원 헤더 없음
    r = client.post("/api/v1/alerts/anykey/ack", headers={"X-API-Key": settings.twin_api_key or "test"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "IDENTITY_REQUIRED"


def test_resolve_requires_identity(client):
    from twin.config import settings
    r = client.post("/api/v1/alerts/anykey/resolve", headers={"X-API-Key": settings.twin_api_key or "test"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "IDENTITY_REQUIRED"
