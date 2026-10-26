"""X6b 수술실 블록 스케줄 최적화 — OR-Tools CP-SAT (워커에서만 import).

설계(platform-expansion-v2-p2 §3.2): interval var + room별/surgeon별 NoOverlap +
room_type 매칭 + avail_window. 목적=makespan 최소. 시간 상한(VM 보호).
DES(or_capacity)=가동률 평가와 역할 분리 — 여긴 배치 해 산출.
"""
from __future__ import annotations

from ..config import settings


def optimize_or_schedule(cases: list[dict], rooms: list[dict],
                         max_sec: float | None = None) -> dict:
    """cases:[{id,duration,surgeon?,required_room_type?}] · rooms:[{id,type?,avail?(분)}]
    → {assignments, utilization, makespan, unscheduled}. CPU·시간상한."""
    from ortools.sat.python import cp_model
    # 자원 고갈 방어(H2) — 모델 크기 상한(빌드 단계 OOM 차단)
    if len(cases) > settings.or_max_cases or len(rooms) > settings.or_max_rooms:
        return {"assignments": [], "utilization": 0.0, "makespan": None,
                "unscheduled": [c.get("id") for c in cases], "status": "REJECTED_TOO_LARGE",
                "solveSec": 0.0}
    max_sec = max_sec or settings.or_optimize_max_sec
    model = cp_model.CpModel()
    horizon = sum(int(c.get("duration", 60)) for c in cases) + max(
        (int(r.get("avail", 480)) for r in rooms), default=480)

    room_ids = [r["id"] for r in rooms]
    room_type = {r["id"]: r.get("type") for r in rooms}
    room_avail = {r["id"]: int(r.get("avail", 480)) for r in rooms}

    # 각 케이스 × 호환 룸별 optional interval
    starts, ends, presences = {}, {}, {}
    case_rooms: dict[str, list[str]] = {}
    intervals_by_room: dict[str, list] = {rid: [] for rid in room_ids}
    intervals_by_surgeon: dict[str, list] = {}
    assigned_bool: dict[str, list] = {}

    for c in cases:
        cid, dur = c["id"], int(c.get("duration", 60))
        req_type = c.get("required_room_type")
        compat = [rid for rid in room_ids if req_type is None or room_type.get(rid) == req_type]
        case_rooms[cid] = compat
        assigned_bool[cid] = []
        for rid in compat:
            pres = model.NewBoolVar(f"p_{cid}_{rid}")
            s = model.NewIntVar(0, horizon, f"s_{cid}_{rid}")
            e = model.NewIntVar(0, horizon, f"e_{cid}_{rid}")
            iv = model.NewOptionalIntervalVar(s, dur, e, pres, f"iv_{cid}_{rid}")
            model.Add(e <= room_avail[rid]).OnlyEnforceIf(pres)
            starts[(cid, rid)] = s
            ends[(cid, rid)] = e
            presences[(cid, rid)] = pres
            intervals_by_room[rid].append(iv)
            assigned_bool[cid].append(pres)
            sg = c.get("surgeon")
            if sg:
                intervals_by_surgeon.setdefault(sg, []).append(iv)
        # 케이스는 최대 1개 룸 배정(미배정 허용)
        model.Add(sum(assigned_bool[cid]) <= 1)

    for rid in room_ids:
        if intervals_by_room[rid]:
            model.AddNoOverlap(intervals_by_room[rid])
    for sg, ivs in intervals_by_surgeon.items():
        if len(ivs) > 1:
            model.AddNoOverlap(ivs)

    # 목적: 배정 최대화(우선) - makespan 최소화(차선)
    makespan = model.NewIntVar(0, horizon, "makespan")
    for c in cases:
        for rid in case_rooms[c["id"]]:
            model.Add(makespan >= ends[(c["id"], rid)]).OnlyEnforceIf(presences[(c["id"], rid)])
    total_assigned = sum(p for cid in assigned_bool for p in assigned_bool[cid])
    model.Maximize(total_assigned * horizon - makespan)

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = float(max_sec)
    status = solver.Solve(model)

    assignments, scheduled = [], set()
    if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        for c in cases:
            for rid in case_rooms[c["id"]]:
                if solver.Value(presences[(c["id"], rid)]):
                    st = solver.Value(starts[(c["id"], rid)])
                    assignments.append({"case": c["id"], "room": rid, "start": st,
                                        "end": st + int(c.get("duration", 60))})
                    scheduled.add(c["id"])
    unscheduled = [c["id"] for c in cases if c["id"] not in scheduled]
    busy = sum(int(c.get("duration", 60)) for c in cases if c["id"] in scheduled)
    capacity = sum(room_avail.values()) or 1
    return {
        "assignments": sorted(assignments, key=lambda a: (a["room"], a["start"])),
        "utilization": round(busy / capacity, 3),
        "makespan": int(solver.Value(makespan)) if status in (cp_model.OPTIMAL, cp_model.FEASIBLE) else None,
        "unscheduled": unscheduled,
        "status": solver.StatusName(status),
        "solveSec": round(solver.WallTime(), 2),
    }
