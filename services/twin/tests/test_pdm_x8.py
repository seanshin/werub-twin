"""X8 기기 정밀화 — 고장률 가중·availability KPI·maint_schedule What-if·무회귀."""
from datetime import datetime, timezone


def test_failure_rate_weight():
    from twin.risk import pdm
    now = datetime.now(timezone.utc)
    base = dict(status="WORKING", next_inspection=None, last_maintenance_at=None, now=now)
    # 동일 고장수(4)지만 정비빈도 다름 → 고장률 높은 쪽 riskScore↑
    high_rate = pdm.score(**base, maintenance_count=4, failure_count=4)   # rate 1.0
    low_rate = pdm.score(**base, maintenance_count=40, failure_count=4)   # rate 0.1
    assert high_rate["failureRate"] == 1.0 and low_rate["failureRate"] == 0.1
    assert high_rate["riskScore"] > low_rate["riskScore"]
    # 기존 계약 유지(필드 존재)
    assert {"riskScore", "riskLevel", "overdueInspection"} <= set(high_rate)


def test_pdm_backward_compat():
    """failure_count=0이면 고장률 가중 0 — 기존 동작 무회귀."""
    from twin.risk import pdm
    now = datetime.now(timezone.utc)
    r = pdm.score(status="WORKING", next_inspection=None, last_maintenance_at=None,
                  maintenance_count=0, failure_count=0, now=now)
    assert r["failureRate"] == 0.0


def test_availability_kpi(client, doctor_headers):
    from twin.db import SessionLocal
    from twin.models import Twin
    with SessionLocal() as db:
        db.add(Twin(twin_id="d1", twin_type="device", model="dev.v1", current_state={"status": "WORKING"}))
        db.add(Twin(twin_id="d2", twin_type="device", model="dev.v1", current_state={"status": "WORKING"}))
        db.add(Twin(twin_id="d3", twin_type="device", model="dev.v1", current_state={"status": "BROKEN"}))
        db.commit()
    r = client.get("/api/v1/kpi/devices?metric=availability", headers=doctor_headers)
    d = r.json()
    assert r.status_code == 200
    assert d["data"]["working"] == 2 and d["data"]["down"] == 1
    assert abs(d["data"]["availability"] - 0.667) < 0.01
    assert "가동시간 아님" in d["meta"]["note"]  # 데이터 한계 명시


def test_maint_schedule_whatif():
    from twin.sim.scenarios_p2 import run_p2_scenario
    res = run_p2_scenario("maint_schedule", {"total_devices": 12, "concurrent_maint": 3,
                                             "devices_to_inspect": 6, "maint_hours": 4})
    k = res["scenario"]["kpi"]
    assert k["min_available"] == 9          # 12 - 3
    assert k["rounds"] == 2                  # 6/3
    assert k["total_window_hours"] == 8.0    # 2 × 4


def test_maint_schedule_worker_routing():
    """워커 _process_job이 maint_schedule을 P2 시나리오로 라우팅(DES 아님) — 라이브 회귀 방지."""
    from twin.db import SessionLocal
    from twin.models import SimJob
    from twin.worker import _process_job
    with SessionLocal() as db:
        job = SimJob(scenario_type="maint_schedule",
                     params={"total_devices": 10, "concurrent_maint": 2, "devices_to_inspect": 4},
                     status="queued")
        db.add(job)
        db.commit()
        jid = job.job_id
    _process_job(jid)
    with SessionLocal() as db:
        job = db.get(SimJob, jid)
        kpi = ((job.result or {}).get("scenario") or {}).get("kpi") or {}
    assert job.status == "done"
    assert kpi.get("min_available") == 8      # maint KPI (DES bed 아님)
    assert kpi.get("rounds") == 2
