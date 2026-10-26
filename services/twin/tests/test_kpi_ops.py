"""운영 KPI /ops 다분기 — invalid·bed_occupancy(트윈)·ICU/ER/OR(ops-summary)·HIS(turnover/flow)."""


def _seed_beds(states):
    """facility 트윈 시드. states=[{ward,status}, ...]."""
    from twin.db import SessionLocal
    from twin.models import Twin
    with SessionLocal() as db:
        for i, st in enumerate(states):
            db.add(Twin(twin_id=f"bed-{i}", twin_type="facility", current_state=st))
        db.commit()


def _seed_ops(state):
    from twin.db import SessionLocal
    from twin.models import Twin
    with SessionLocal() as db:
        db.add(Twin(twin_id="ops-summary", twin_type="ops", current_state=state))
        db.commit()


def test_ops_invalid_metric_422(client, doctor_headers):
    r = client.get("/api/v1/kpi/ops?metric=bogus", headers=doctor_headers)
    assert r.status_code == 422 and r.json()["error"]["code"] == "INVALID_METRIC"


def test_bed_occupancy_twin(client, doctor_headers):
    _seed_beds([{"ward": "A", "status": "OCCUPIED"}, {"ward": "A", "status": "free"},
                {"ward": "B", "status": "occupied"}])
    r = client.get("/api/v1/kpi/ops?metric=bed_occupancy", headers=doctor_headers)
    d = r.json()["data"]
    assert d["total"] == 3 and d["occupied"] == 2 and d["value"] == round(2 / 3, 3)
    # ward 필터
    rw = client.get("/api/v1/kpi/ops?metric=bed_occupancy&ward=A", headers=doctor_headers)
    assert rw.json()["data"]["total"] == 2 and rw.json()["data"]["occupied"] == 1


def test_icu_er_or_from_ops_summary(client, doctor_headers):
    _seed_ops({"icu": {"total": 10, "occupied": 6},
               "er": {"avgWait": 25, "current": 8, "total": 40, "byLevel": {"1": 2}},
               "or": {"rooms": 4, "active": 2, "scheduled": 5}})
    assert client.get("/api/v1/kpi/ops?metric=icu_occupancy", headers=doctor_headers).json()["data"]["value"] == 0.6
    assert client.get("/api/v1/kpi/ops?metric=er_wait", headers=doctor_headers).json()["data"]["value"] == 25
    erl = client.get("/api/v1/kpi/ops?metric=er_load", headers=doctor_headers).json()["data"]
    assert erl["current"] == 8 and erl["byLevel"] == {"1": 2}
    orr = client.get("/api/v1/kpi/ops?metric=or_utilization", headers=doctor_headers).json()["data"]
    assert orr["value"] == 0.5 and orr["rooms"] == 4


def test_icu_occupancy_rate_fallback(client, doctor_headers):
    """total 없으면 occupancyRate(%) → ratio 변환."""
    _seed_ops({"icu": {"occupancyRate": 80}})
    assert client.get("/api/v1/kpi/ops?metric=icu_occupancy", headers=doctor_headers).json()["data"]["value"] == 0.8


def test_avg_stay_and_turnover_his(client, doctor_headers, monkeypatch):
    from twin.clients.his import HISClient
    monkeypatch.setattr(HISClient, "admission_trends", lambda self: {
        "avgStayDays": 4.2, "totalDischarges": 30,
        "dailyTrends": [{"date": "2026-06-01"}, {"date": "2026-06-10"}]})
    _seed_beds([{"status": "OCCUPIED"}, {"status": "free"}, {"status": "free"}])  # beds=3
    assert client.get("/api/v1/kpi/ops?metric=avg_stay", headers=doctor_headers).json()["data"]["value"] == 4.2
    tv = client.get("/api/v1/kpi/ops?metric=bed_turnover", headers=doctor_headers).json()["data"]
    assert tv["discharges"] == 30 and tv["beds"] == 3 and tv["window_days"] == 10
    assert tv["value"] == round(30 / 3 / 10, 4)


def test_patient_flow_his(client, doctor_headers, monkeypatch):
    from twin.clients.his import HISClient
    monkeypatch.setattr(HISClient, "patient_flow", lambda self: {"admissions": 12, "discharges": 9})
    d = client.get("/api/v1/kpi/ops?metric=patient_flow", headers=doctor_headers).json()["data"]
    assert d["metric"] == "patient_flow" and d["admissions"] == 12 and d["discharges"] == 9
