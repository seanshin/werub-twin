"""트윈 레지스트리 API — list(타입·병동 필터·페이지)·get(404)·state(시간필터). require_api_key."""
from datetime import datetime, timedelta, timezone


def _seed():
    from twin.db import SessionLocal
    from twin.models import Twin, TwinState
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        db.add(Twin(twin_id="bed-1", twin_type="facility", current_state={"ward": "A"}))
        db.add(Twin(twin_id="bed-2", twin_type="facility", current_state={"ward": "B"}))
        db.add(Twin(twin_id="dev-1", twin_type="device", current_state={}))
        for i in range(3):
            db.add(TwinState(twin_id="bed-1", ts=now - timedelta(hours=i), state={"riskScore": i}))
        db.commit()


def test_twins_requires_api_key(client):
    assert client.get("/api/v1/twins").status_code == 401


def test_list_twins_type_and_ward_filter(client, doctor_headers):
    _seed()
    # 타입 필터 → total 반영
    r = client.get("/api/v1/twins?type=facility", headers=doctor_headers)
    assert r.status_code == 200 and r.json()["meta"]["total"] == 2
    # 병동 필터(현 페이지 후처리)
    rw = client.get("/api/v1/twins?type=facility&ward=A", headers=doctor_headers)
    assert len(rw.json()["data"]) == 1 and rw.json()["data"][0]["twin_id"] == "bed-1"


def test_list_twins_pagination_meta(client, doctor_headers):
    _seed()
    r = client.get("/api/v1/twins?page=1&size=2", headers=doctor_headers)
    m = r.json()["meta"]
    assert m["page"] == 1 and m["size"] == 2 and m["total"] == 3
    assert len(r.json()["data"]) == 2


def test_get_twin_and_404(client, doctor_headers):
    _seed()
    assert client.get("/api/v1/twins/bed-1", headers=doctor_headers).json()["data"]["twin_id"] == "bed-1"
    r = client.get("/api/v1/twins/nope", headers=doctor_headers)
    assert r.status_code == 404 and r.json()["error"]["code"] == "TWIN_NOT_FOUND"


def test_twin_state_time_filter(client, doctor_headers):
    _seed()
    r = client.get("/api/v1/twins/bed-1/state", headers=doctor_headers)
    assert r.status_code == 200 and r.json()["meta"]["count"] == 3
    # from 필터(미래 시각) → 0건 (params로 전달해 +00:00 인코딩)
    future = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
    r2 = client.get("/api/v1/twins/bed-1/state", params={"from": future}, headers=doctor_headers)
    assert r2.status_code == 200 and r2.json()["meta"]["count"] == 0
