"""예측 What-if 이산사건 시뮬레이션 (SimPy).

기존 HIS `simulator`(시각화 데모)와 달리, 실데이터로 캘리브레이션된 파라미터로
"병상/인력 시나리오별 KPI(회전율·대기시간·점유율)"를 예측한다 (GAP G1).

scenario_type:
  - bed_capacity : 병상 수 변경 영향 (입원 흐름)
  - er_staffing  : 응급실 인력 변경 영향 (대기시간)
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass, field

import numpy as np
import simpy


@dataclass
class SimParams:
    horizon_hours: int = 168          # 시뮬 기간 (기본 1주)
    # 입원/병상
    num_beds: int = 100               # 가용 병상
    arrival_per_hour: float = 4.0     # 입원 도착률 (포아송)
    los_hours_mean: float = 72.0      # 평균 재원시간
    # 응급실
    er_arrival_per_hour: float = 3.0
    er_servers: int = 3               # 진료 인력/베이
    er_service_min_mean: float = 40.0
    seed: int = 42

    @classmethod
    def from_scenario(cls, scenario_type: str, params: dict, baseline: "SimParams | None" = None) -> "SimParams":
        p = baseline or cls()
        if scenario_type == "bed_capacity":
            p.num_beds = int(params.get("num_beds", p.num_beds)) + int(params.get("add_beds", 0))
            p.arrival_per_hour = float(params.get("arrival_per_hour", p.arrival_per_hour))
            p.los_hours_mean = float(params.get("los_hours_mean", p.los_hours_mean))
        elif scenario_type == "er_staffing":
            p.er_servers = int(params.get("er_servers", p.er_servers)) + int(params.get("add_staff", 0))
            p.er_arrival_per_hour = float(params.get("er_arrival_per_hour", p.er_arrival_per_hour))
            p.er_service_min_mean = float(params.get("er_service_min_mean", p.er_service_min_mean))
        p.horizon_hours = int(params.get("horizon_hours", p.horizon_hours))
        return p


@dataclass
class _Acc:
    wait_times: list[float] = field(default_factory=list)
    discharges: int = 0
    admitted: int = 0
    rejected: int = 0
    occupancy_samples: list[float] = field(default_factory=list)


def _bed_patient(env, beds, p: SimParams, rng, acc: _Acc):
    acc.admitted += 1
    t0 = env.now
    with beds.request() as req:
        # 병상 없으면 대기 (시간 단위)
        yield req
        acc.wait_times.append(env.now - t0)
        los = max(1.0, rng.exponential(p.los_hours_mean))
        yield env.timeout(los)
        acc.discharges += 1


def _bed_source(env, beds, p: SimParams, rng, acc: _Acc):
    while True:
        yield env.timeout(rng.exponential(1.0 / max(p.arrival_per_hour, 1e-6)))
        env.process(_bed_patient(env, beds, p, rng, acc))


def _occupancy_monitor(env, beds, p: SimParams, acc: _Acc):
    while True:
        acc.occupancy_samples.append(beds.count / max(p.num_beds, 1))
        yield env.timeout(1.0)


def _run_bed_model(p: SimParams) -> dict:
    rng = np.random.default_rng(p.seed)
    env = simpy.Environment()
    beds = simpy.Resource(env, capacity=p.num_beds)
    acc = _Acc()
    env.process(_bed_source(env, beds, p, rng, acc))
    env.process(_occupancy_monitor(env, beds, p, acc))
    env.run(until=p.horizon_hours)

    days = p.horizon_hours / 24.0
    turnover = acc.discharges / max(p.num_beds, 1) / max(days, 1e-6)  # 회전율(회/병상/일)
    avg_occ = statistics.fmean(acc.occupancy_samples) if acc.occupancy_samples else 0.0
    avg_wait = statistics.fmean(acc.wait_times) if acc.wait_times else 0.0
    return {
        "kpi": {
            "bed_turnover_per_day": round(turnover, 3),
            "avg_bed_occupancy": round(avg_occ, 3),
            "avg_admission_wait_hours": round(avg_wait, 2),
            "admitted": acc.admitted,
            "discharged": acc.discharges,
        },
        "params": {"num_beds": p.num_beds, "arrival_per_hour": p.arrival_per_hour,
                   "los_hours_mean": p.los_hours_mean, "horizon_hours": p.horizon_hours},
    }


def _er_patient(env, staff, p: SimParams, rng, acc: _Acc):
    t0 = env.now
    with staff.request() as req:
        yield req
        acc.wait_times.append((env.now - t0) * 60.0)  # 분
        svc = max(1.0, rng.exponential(p.er_service_min_mean)) / 60.0  # 시간
        yield env.timeout(svc)
        acc.discharges += 1


def _er_source(env, staff, p: SimParams, rng, acc: _Acc):
    while True:
        yield env.timeout(rng.exponential(1.0 / max(p.er_arrival_per_hour, 1e-6)))
        acc.admitted += 1
        env.process(_er_patient(env, staff, p, rng, acc))


def _run_er_model(p: SimParams) -> dict:
    rng = np.random.default_rng(p.seed)
    env = simpy.Environment()
    staff = simpy.Resource(env, capacity=p.er_servers)
    acc = _Acc()
    env.process(_er_source(env, staff, p, rng, acc))
    env.run(until=p.horizon_hours)
    avg_wait = statistics.fmean(acc.wait_times) if acc.wait_times else 0.0
    p95 = float(np.percentile(acc.wait_times, 95)) if acc.wait_times else 0.0
    return {
        "kpi": {
            "er_avg_wait_min": round(avg_wait, 1),
            "er_p95_wait_min": round(p95, 1),
            "er_seen": acc.discharges,
            "er_servers": p.er_servers,
        },
        "params": {"er_servers": p.er_servers, "er_arrival_per_hour": p.er_arrival_per_hour,
                   "er_service_min_mean": p.er_service_min_mean, "horizon_hours": p.horizon_hours},
    }


def run_er_sweep(arrival_per_hour: float, service_min_mean: float, servers_list: list[int],
                 horizon_hours: int = 168, sla_p95_min: float = 60.0) -> dict:
    """ER 인력 스윕: 인력 수별 대기 KPI + SLA(p95) 충족 최소 인력 추천."""
    results = []
    for s in servers_list:
        p = SimParams(er_servers=int(s), er_arrival_per_hour=arrival_per_hour,
                      er_service_min_mean=service_min_mean, horizon_hours=horizon_hours)
        results.append({"servers": int(s), **_run_er_model(p)["kpi"]})
    rec = next((x for x in results if x["er_p95_wait_min"] <= sla_p95_min), results[-1] if results else None)
    return {
        "results": results,
        "recommended": ({"servers": rec["servers"], "p95_wait_min": rec["er_p95_wait_min"],
                         "avg_wait_min": rec["er_avg_wait_min"], "sla_p95_min": sla_p95_min} if rec else None),
        "inputs": {"arrival_per_hour": arrival_per_hour, "service_min_mean": service_min_mean,
                   "horizon_hours": horizon_hours},
    }


def run_bed_sweep(arrival_per_hour: float, los_hours_mean: float, beds_list: list[int],
                  horizon_hours: int = 336, sla_wait_h: float = 4.0) -> dict:
    """병상 수 스윕: 수별 점유율·입원대기 + 대기 SLA 충족 최소 병상 추천."""
    results = []
    for nb in beds_list:
        p = SimParams(num_beds=int(nb), arrival_per_hour=arrival_per_hour,
                      los_hours_mean=los_hours_mean, horizon_hours=horizon_hours)
        results.append({"num_beds": int(nb), **_run_bed_model(p)["kpi"]})
    rec = next((x for x in results if x["avg_admission_wait_hours"] <= sla_wait_h), results[-1] if results else None)
    return {
        "results": results,
        "recommended": ({"num_beds": rec["num_beds"], "avg_wait_h": rec["avg_admission_wait_hours"],
                         "occupancy": rec["avg_bed_occupancy"], "sla_wait_h": sla_wait_h} if rec else None),
        "inputs": {"arrival_per_hour": arrival_per_hour, "los_hours_mean": los_hours_mean},
    }


def run_simulation(scenario_type: str, params: dict, baseline: dict | None = None) -> dict:
    """시나리오 실행 → KPI. baseline 동시 실행 시 delta 포함."""
    p = SimParams.from_scenario(scenario_type, params)
    runner = _run_er_model if scenario_type == "er_staffing" else _run_bed_model
    scenario_result = runner(p)

    out: dict = {"scenario_type": scenario_type, "scenario": scenario_result}
    if baseline is not None:
        bp = SimParams.from_scenario(scenario_type, baseline)
        base_result = runner(bp)
        out["baseline"] = base_result
        out["delta"] = {
            k: round(scenario_result["kpi"][k] - base_result["kpi"].get(k, 0), 3)
            for k in scenario_result["kpi"]
            if isinstance(scenario_result["kpi"][k], (int, float))
        }
    return out
