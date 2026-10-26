"""Pulse 예후 What-if 엔드포인트 + worker 핸들러 테스트.

전형환자·관리자·flag-gated·비동기 잡. 실 Pulse 호출은 mock(워커 핸들러).
"""
_URL = "/api/v1/kpi/pulse-forecast"
_BODY = {"scenario": "hemorrhage", "severity": 0.6, "profile": "adult_male",
         "horizon_s": 600, "sample_s": 60}


def test_disabled_returns_503(client, admin_headers):
    """기본 pulse_enabled=False → 503(무영향)."""
    r = client.post(_URL, json=_BODY, headers=admin_headers)
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "PULSE_DISABLED"


def test_admin_gate_forbids_non_admin(client, doctor_headers):
    """관리자 전용 — 의사 역할은 403(disabled보다 먼저)."""
    r = client.post(_URL, json=_BODY, headers=doctor_headers)
    assert r.status_code == 403


def test_bad_scenario_422(client, admin_headers, monkeypatch):
    from twin.config import settings
    monkeypatch.setattr(settings, "pulse_enabled", True)
    r = client.post(_URL, json={**_BODY, "scenario": "nope"}, headers=admin_headers)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "BAD_SCENARIO"


def test_enqueue_202_and_poll(client, admin_headers, monkeypatch):
    from twin.config import settings
    monkeypatch.setattr(settings, "pulse_enabled", True)
    r = client.post(_URL, json=_BODY, headers=admin_headers)
    assert r.status_code == 202
    data = r.json()["data"]
    assert data["status"] == "queued"
    jid = data["jobId"]
    assert data["pollUrl"].endswith(jid)
    # 폴링 — 워커 미가동이라 queued 유지(엔드포인트 계약 검증)
    p = client.get(f"{_URL}/{jid}", headers=admin_headers)
    assert p.status_code == 200
    assert p.json()["data"]["status"] == "queued"


def test_poll_unknown_404(client, admin_headers):
    r = client.get(f"{_URL}/nonexistent", headers=admin_headers)
    assert r.status_code == 404


def test_horizon_capped(client, admin_headers, monkeypatch):
    """horizon 상한(pulse_max_horizon_s) — FMEA F19."""
    from twin.config import settings
    monkeypatch.setattr(settings, "pulse_enabled", True)
    monkeypatch.setattr(settings, "pulse_max_horizon_s", 300)
    r = client.post(_URL, json={**_BODY, "horizon_s": 99999}, headers=admin_headers)
    assert r.status_code == 202
    assert r.json()["meta"]["horizonS"] == 300


def test_worker_builds_news2_trajectory(client, monkeypatch):
    """worker 핸들러: Pulse mock → news2Trajectory가 악화(밴드 상승) 반영."""
    import twin.clients.pulse as pulse_mod
    from twin import worker
    from twin.db import SessionLocal
    from twin.models import SimJob

    # 악화 궤적(SpO2↓·HR↑·RR↑) 반환하는 가짜 PulseClient
    fake_traj = [
        {"t_s": 0, "HeartRate": 72, "SystolicArterialPressure": 114,
         "RespirationRate": 12, "OxygenSaturation": 0.97},
        {"t_s": 300, "HeartRate": 112, "SystolicArterialPressure": 95,
         "RespirationRate": 22, "OxygenSaturation": 0.90},
        {"t_s": 600, "HeartRate": 130, "SystolicArterialPressure": 84,
         "RespirationRate": 26, "OxygenSaturation": 0.84},
    ]

    class _FakePulse:
        def simulate(self, **kw):
            return {"engine": "pulse-4.3.1", "trajectory": fake_traj}

    monkeypatch.setattr(pulse_mod, "PulseClient", _FakePulse)

    with SessionLocal() as db:
        job = SimJob(scenario_type="pulse_forecast", status="queued",
                     params={"scenario": "hemorrhage", "state": "StandardMale",
                             "actions": [], "duration_s": 600, "sample_s": 300})
        db.add(job)
        db.commit()
        jid = job.job_id

    worker._process_job(jid)

    with SessionLocal() as db:
        job = db.get(SimJob, jid)
        assert job.status == "done"
        res = job.result
        assert "news2Trajectory" in res and "disclaimer" in res
        nt = res["news2Trajectory"]
        assert nt[0]["news2"] < nt[-1]["news2"]          # 악화(점수 상승)
        assert nt[-1]["band"] in ("medium", "high")       # 마지막 밴드 격상
