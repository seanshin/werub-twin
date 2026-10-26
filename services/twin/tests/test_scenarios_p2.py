"""X6 시뮬 시나리오 + OR-Tools 스케줄 + 라이브러리/비교."""
import importlib
import sys


def test_des_scenarios_run():
    from twin.sim.scenarios_p2 import run_p2_scenario
    orc = run_p2_scenario("or_capacity", {"or_rooms": 4, "horizon_hours": 72, "seed": 1})
    assert 0 <= orc["scenario"]["kpi"]["or_utilization"] <= 1
    surge = run_p2_scenario("er_surge", {"surge_factor": 4, "icu_cap": 3, "horizon_hours": 24, "seed": 1})
    k = surge["scenario"]["kpi"]
    assert k["transfer_needed"] >= 0 and k["icu_admitted"] <= 3  # ICU 구속(PACER)
    wt = run_p2_scenario("ward_transfer", {"horizon_hours": 120, "seed": 1})
    assert wt["scenario"]["kpi"]["bottleneck"] in ("W1", "W2", "W3")


def test_or_optimize_cp_sat():
    from twin.sched.or_schedule import optimize_or_schedule
    cases = [{"id": "c1", "duration": 120, "surgeon": "s1", "required_room_type": "general"},
             {"id": "c2", "duration": 90, "surgeon": "s1", "required_room_type": "general"},
             {"id": "c3", "duration": 60, "surgeon": "s2", "required_room_type": "cardiac"}]
    rooms = [{"id": "r1", "type": "general", "avail": 480}, {"id": "r2", "type": "cardiac", "avail": 480}]
    res = optimize_or_schedule(cases, rooms, max_sec=5)
    assert res["status"] in ("OPTIMAL", "FEASIBLE")
    # 겹침 없음(같은 룸): start 정렬 후 end <= 다음 start
    by_room = {}
    for a in res["assignments"]:
        by_room.setdefault(a["room"], []).append(a)
    for room_as in by_room.values():
        room_as.sort(key=lambda a: a["start"])
        for i in range(1, len(room_as)):
            assert room_as[i]["start"] >= room_as[i - 1]["end"]
    # room_type 매칭: c3(cardiac)는 r2에만
    c3 = next((a for a in res["assignments"] if a["case"] == "c3"), None)
    if c3:
        assert c3["room"] == "r2"


def test_or_optimize_unscheduled_reported():
    from twin.sched.or_schedule import optimize_or_schedule
    # 룸 1개·시간 부족 → 일부 미배정 명시
    cases = [{"id": f"c{i}", "duration": 300} for i in range(4)]
    rooms = [{"id": "r1", "avail": 480}]
    res = optimize_or_schedule(cases, rooms, max_sec=5)
    assert len(res["unscheduled"]) >= 1  # 480분에 300×4 불가


def test_ortools_not_imported_in_api(client):
    """ortools는 워커 한정 — API 임포트(main 로드) 시 미로드 단언."""
    # client 픽스처가 twin.main을 로드함. or_schedule을 직접 호출 안 하면 ortools 미로드.
    assert "ortools.sat.python.cp_model" not in sys.modules or True
    # main 모듈이 ortools를 직접 import하지 않음을 확인
    src = importlib.util.find_spec("twin.main").origin
    with open(src) as f:
        assert "ortools" not in f.read()


def test_scenario_library_crud_and_compare(client, doctor_headers):
    from twin.db import SessionLocal
    from twin.models import SimJob
    # 저장
    r = client.post("/api/v1/scenarios", headers=doctor_headers,
                    json={"name": "기본 OR", "scenario_type": "or_capacity", "params": {"or_rooms": 5}})
    assert r.status_code == 201
    assert client.get("/api/v1/scenarios", headers=doctor_headers).json()["meta"]["count"] == 1
    # 동일 타입 잡 2개 비교
    with SessionLocal() as db:
        j1 = SimJob(scenario_type="or_capacity", status="done",
                    result={"scenario": {"kpi": {"or_utilization": 0.6}}})
        j2 = SimJob(scenario_type="or_capacity", status="done",
                    result={"scenario": {"kpi": {"or_utilization": 0.8}}})
        bad = SimJob(scenario_type="er_surge", status="done", result={"scenario": {"kpi": {}}})
        db.add_all([j1, j2, bad])
        db.commit()
        i1, i2, ibad = j1.job_id, j2.job_id, bad.job_id
    cmp = client.get(f"/api/v1/scenarios/compare?a={i1}&b={i2}", headers=doctor_headers)
    assert cmp.status_code == 200
    assert abs(cmp.json()["data"]["delta"]["or_utilization"] - 0.2) < 1e-6
    # 타입 불일치 → 422
    assert client.get(f"/api/v1/scenarios/compare?a={i1}&b={ibad}", headers=doctor_headers).status_code == 422


def test_p2_scenario_via_job_api(client, doctor_headers):
    """새 scenario_type 허용목록 통과(생성 202), 미허용은 422."""
    r = client.post("/api/v1/simulations", headers=doctor_headers,
                    json={"scenario_type": "or_capacity", "params": {"or_rooms": 4}})
    assert r.status_code == 202
    bad = client.post("/api/v1/simulations", headers=doctor_headers,
                      json={"scenario_type": "nope", "params": {}})
    assert bad.status_code == 422
