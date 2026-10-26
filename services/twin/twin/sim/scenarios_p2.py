"""X6 신규 시뮬 시나리오 (P2) — OR 가동률·ER 서지·병동 전동. SimPy/통계, CPU.

설계(platform-expansion-v2-p2 §3.1): 기존 DES 패턴 복제.
- or_capacity : 수술실 수×케이스 → 가동률·대기
- er_surge    : ER 도착률 K배 스파이크 + PACER ICU 구속(초과 시 수술 캡)
- ward_transfer: 병동 간 전동 그래프 → 병목(SimPy 라우팅 근사; Ciw PoC는 후속)
"""
from __future__ import annotations

import statistics

import numpy as np
import simpy

from ..config import settings

P2_SCENARIOS = ("or_capacity", "er_surge", "ward_transfer", "maint_schedule")


def _horizon(params: dict, default: int) -> int:
    """자원 고갈 방어(H1) — horizon 상한 클램프(워커 한정 import 경로 방어)."""
    return max(1, min(int(params.get("horizon_hours", default)), settings.sim_max_horizon_hours))


def _run_or_capacity(params: dict) -> dict:
    rooms = int(params.get("or_rooms", 5))
    arrival = float(params.get("case_per_hour", 0.6))
    dur_mean = float(params.get("case_dur_h", 2.5))
    horizon = _horizon(params, 168)
    seed = int(params.get("seed", 42))
    rng = np.random.default_rng(seed)
    env = simpy.Environment()
    res = simpy.Resource(env, capacity=rooms)
    waits: list[float] = []
    busy_samples: list[float] = []
    done = [0]

    def case(env):
        t0 = env.now
        with res.request() as r:
            yield r
            waits.append(env.now - t0)
            yield env.timeout(max(0.25, rng.exponential(dur_mean)))
            done[0] += 1

    def source(env):
        while True:
            yield env.timeout(rng.exponential(1.0 / max(arrival, 1e-6)))
            env.process(case(env))

    def mon(env):
        while True:
            busy_samples.append(res.count / max(rooms, 1))
            yield env.timeout(1.0)

    env.process(source(env))
    env.process(mon(env))
    env.run(until=horizon)
    return {"kpi": {"or_utilization": round(statistics.fmean(busy_samples) if busy_samples else 0, 3),
                    "or_avg_wait_h": round(statistics.fmean(waits) if waits else 0, 2),
                    "or_cases_done": done[0], "or_rooms": rooms},
            "params": {"or_rooms": rooms, "case_per_hour": arrival, "case_dur_h": dur_mean}}


def _run_er_surge(params: dict) -> dict:
    """ER 도착률 K배 스파이크. PACER: ICU 가용이 구속 → 초과 입원은 전원 필요로 집계."""
    base_arrival = float(params.get("er_arrival_per_hour", 3.0))
    k = float(params.get("surge_factor", 3.0))
    servers = int(params.get("er_servers", 3))
    svc_min = float(params.get("er_service_min_mean", 40.0))
    icu_cap = int(params.get("icu_cap", 8))
    admit_rate = float(params.get("admit_rate", 0.25))  # ER→입원 비율
    horizon = _horizon(params, 24)
    seed = int(params.get("seed", 42))
    rng = np.random.default_rng(seed)
    env = simpy.Environment()
    staff = simpy.Resource(env, capacity=servers)
    icu = simpy.Container(env, capacity=icu_cap, init=0)
    waits: list[float] = []
    seen = [0]
    need_transfer = [0]
    admitted = [0]

    def patient(env):
        t0 = env.now
        with staff.request() as r:
            yield r
            waits.append((env.now - t0) * 60.0)
            yield env.timeout(max(1.0, rng.exponential(svc_min)) / 60.0)
            seen[0] += 1
            if rng.random() < admit_rate:
                if icu.level < icu_cap:
                    yield icu.put(1)
                    admitted[0] += 1
                else:
                    need_transfer[0] += 1   # ICU 만실 → 전원 필요(수술/중환 캡)

    def source(env):
        while True:
            yield env.timeout(rng.exponential(1.0 / max(base_arrival * k, 1e-6)))
            env.process(patient(env))

    env.process(source(env))
    env.run(until=horizon)
    p95 = float(np.percentile(waits, 95)) if waits else 0.0
    return {"kpi": {"er_avg_wait_min": round(statistics.fmean(waits) if waits else 0, 1),
                    "er_p95_wait_min": round(p95, 1), "er_seen": seen[0],
                    "icu_admitted": admitted[0], "transfer_needed": need_transfer[0],
                    "surge_factor": k, "icu_cap": icu_cap},
            "params": {"surge_factor": k, "er_servers": servers, "icu_cap": icu_cap}}


def _run_ward_transfer(params: dict) -> dict:
    """병동 간 전동 흐름 근사 — 라우팅 확률 행렬로 병동별 도착·대기 추정. 병목=최대 점유."""
    wards = params.get("wards") or [{"name": "W1", "beds": 20}, {"name": "W2", "beds": 15},
                                    {"name": "W3", "beds": 10}]
    arrival = float(params.get("arrival_per_hour", 2.0))
    los_mean = float(params.get("los_hours_mean", 72.0))
    horizon = _horizon(params, 336)
    seed = int(params.get("seed", 42))
    rng = np.random.default_rng(seed)
    env = simpy.Environment()
    res = {w["name"]: simpy.Resource(env, capacity=int(w["beds"])) for w in wards}
    occ: dict[str, list[float]] = {w["name"]: [] for w in wards}
    names = [w["name"] for w in wards]

    def stay(env, wname):
        with res[wname].request() as r:
            yield r
            yield env.timeout(max(1.0, rng.exponential(los_mean)))
            # 전동 확률(50%): 다음 병동으로
            if rng.random() < 0.5 and len(names) > 1:
                nxt = names[(names.index(wname) + 1) % len(names)]
                env.process(stay(env, nxt))

    def source(env):
        while True:
            yield env.timeout(rng.exponential(1.0 / max(arrival, 1e-6)))
            env.process(stay(env, names[0]))

    def mon(env):
        while True:
            for w in wards:
                occ[w["name"]].append(res[w["name"]].count / max(int(w["beds"]), 1))
            yield env.timeout(1.0)

    env.process(source(env))
    env.process(mon(env))
    env.run(until=horizon)
    util = {n: round(statistics.fmean(s) if s else 0, 3) for n, s in occ.items()}
    bottleneck = max(util, key=util.get) if util else None
    return {"kpi": {"ward_utilization": util, "bottleneck": bottleneck,
                    "bottleneck_occupancy": util.get(bottleneck) if bottleneck else None},
            "params": {"wards": wards, "arrival_per_hour": arrival}}


def _run_maint_schedule(params: dict) -> dict:
    """X8: 유지보수 일정 What-if — 동시 점검 N대 → 점검 중 최소 가용 대수 추정(합성).
    ⚠️ 가동시간 데이터 부재 → 점검 동시성에 따른 가용성 영향만 계산(정직)."""
    total = int(params.get("total_devices", 12))
    concurrent = int(params.get("concurrent_maint", 3))      # 동시 점검 대수
    maint_hours = float(params.get("maint_hours", 4.0))      # 1대 점검 소요
    to_inspect = int(params.get("devices_to_inspect", 6))    # 점검 필요 대수
    concurrent = max(1, min(concurrent, total))
    # 점검 중에는 해당 기기 비가용 → 최소 가용 = total - concurrent
    min_available = total - concurrent
    rounds = (to_inspect + concurrent - 1) // concurrent     # 배치 수(올림)
    total_window_h = round(rounds * maint_hours, 1)
    return {"kpi": {"min_available": min_available, "min_availability_ratio": round(min_available / total, 3),
                    "rounds": rounds, "total_window_hours": total_window_h,
                    "concurrent_maint": concurrent, "devices_to_inspect": to_inspect},
            "params": {"total_devices": total, "concurrent_maint": concurrent, "maint_hours": maint_hours}}


def run_p2_scenario(scenario_type: str, params: dict) -> dict:
    runner = {"or_capacity": _run_or_capacity, "er_surge": _run_er_surge,
              "ward_transfer": _run_ward_transfer, "maint_schedule": _run_maint_schedule}[scenario_type]
    return {"scenario_type": scenario_type, "scenario": runner(params)}
