"""What-if 시뮬 API — organ 0D·잡 생성/조회·입력검증(자원고갈 방어)·캘리브/sweep(mock)."""


def test_sim_requires_api_key(client):
    assert client.post("/api/v1/simulations", json={"scenario_type": "bed_capacity"}).status_code == 401


# ── organ 0D 시뮬(의존성 없음) ──
def test_organ_sim_base_and_whatif_delta(client, doctor_headers):
    r = client.post("/api/v1/simulations/organ", headers=doctor_headers,
                    json={"model": "cardiovascular", "params": {"hr": 80}, "whatif": {"R": 1.8}})
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["base"]["model"] == "cardiovascular"
    assert "whatif" in d and "delta" in d                  # 수치 델타 산출
    assert all(isinstance(v, (int, float)) for v in d["delta"].values())


def test_organ_sim_invalid_model_422(client, doctor_headers):
    r = client.post("/api/v1/simulations/organ", headers=doctor_headers, json={"model": "brain"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "INVALID_MODEL"


# ── 잡 생성/조회 + 검증 ──
def test_create_simulation_queues_job(client, doctor_headers):
    r = client.post("/api/v1/simulations", headers=doctor_headers,
                    json={"scenario_type": "bed_capacity", "params": {"add_beds": 10}})
    assert r.status_code == 202
    job_id = r.json()["data"]["job_id"]
    assert r.json()["data"]["status"] == "queued"
    # 큐(fakeredis)·DB 반영
    from twin.config import settings
    from twin.db import SessionLocal, get_redis
    from twin.models import SimJob
    assert get_redis().lrange(settings.sim_queue_key, 0, -1) == [job_id]
    with SessionLocal() as db:
        assert db.get(SimJob, job_id) is not None
    # 조회
    g = client.get(f"/api/v1/simulations/{job_id}", headers=doctor_headers)
    assert g.status_code == 200 and g.json()["data"]["job_id"] == job_id


def test_create_invalid_scenario_422(client, doctor_headers):
    r = client.post("/api/v1/simulations", headers=doctor_headers, json={"scenario_type": "teleport"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "INVALID_SCENARIO"


def test_create_horizon_too_large_422(client, doctor_headers):
    r = client.post("/api/v1/simulations", headers=doctor_headers,
                    json={"scenario_type": "bed_capacity", "params": {"horizon_hours": 99999}})
    assert r.status_code == 422 and r.json()["error"]["code"] == "HORIZON_TOO_LARGE"


def test_create_arrival_too_high_422(client, doctor_headers):
    r = client.post("/api/v1/simulations", headers=doctor_headers,
                    json={"scenario_type": "er_staffing", "params": {"er_arrival_per_hour": 9999}})
    assert r.status_code == 422 and r.json()["error"]["code"] == "ARRIVAL_TOO_HIGH"


def test_create_or_model_too_large_422(client, doctor_headers):
    r = client.post("/api/v1/simulations", headers=doctor_headers,
                    json={"scenario_type": "or_optimize", "params": {"cases": list(range(500)), "rooms": []}})
    assert r.status_code == 422 and r.json()["error"]["code"] == "MODEL_TOO_LARGE"


def test_get_simulation_404(client, doctor_headers):
    r = client.get("/api/v1/simulations/nope", headers=doctor_headers)
    assert r.status_code == 404 and r.json()["error"]["code"] == "SIM_JOB_NOT_FOUND"


# ── 캘리브레이션·sweep(외부 HIS/DES는 mock) ──
def test_calibration_preview(client, doctor_headers, monkeypatch):
    import twin.sim.calibration as cal
    monkeypatch.setattr(cal, "calibrate", lambda st: ({"arrival_per_hour": 4.0}, {"derived": {"x": 1}}))
    r = client.get("/api/v1/simulations/calibration?scenario_type=bed_capacity", headers=doctor_headers)
    assert r.status_code == 200
    assert r.json()["data"]["params"]["arrival_per_hour"] == 4.0


def test_er_staffing_sweep(client, doctor_headers, monkeypatch):
    import twin.sim.calibration as cal
    import twin.sim.des as des
    monkeypatch.setattr(cal, "calibrate", lambda st: ({"er_arrival_per_hour": 3.0, "er_service_min_mean": 40.0},
                                                      {"derived": {"src": "HIS"}}))
    monkeypatch.setattr(des, "run_er_sweep",
                        lambda arr, svc, servers, sla_p95_min: {"recommended": servers[0], "rows": []})
    r = client.get("/api/v1/simulations/er-staffing/sweep?min_servers=2&max_servers=4", headers=doctor_headers)
    assert r.status_code == 200
    assert r.json()["data"]["calibration"] == {"src": "HIS"}


def test_bed_capacity_sweep(client, doctor_headers, monkeypatch):
    import twin.sim.calibration as cal
    import twin.sim.des as des
    monkeypatch.setattr(cal, "calibrate", lambda st: ({"arrival_per_hour": 4.0, "los_hours_mean": 72.0},
                                                      {"derived": {"src": "HIS-bed"}}))
    monkeypatch.setattr(des, "run_bed_sweep",
                        lambda arr, los, beds, sla_wait_h: {"recommended": beds[0], "rows": []})
    r = client.get("/api/v1/simulations/bed-capacity/sweep?min_beds=10&max_beds=20&step=5", headers=doctor_headers)
    assert r.status_code == 200
    assert r.json()["data"]["calibration"] == {"src": "HIS-bed"}
