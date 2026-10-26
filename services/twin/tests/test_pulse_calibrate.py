"""Pulse 환자별 정밀 캘리브 역탐색 — 합성 자기검증 (P0).

실데이터·실 Pulse 없이 알고리즘을 검증한다: 합성 대리 생리로 목표 vitals를 만들고,
캘리브가 그 목표를 재현하는 insult를 복원하는지 확인. plan §3·§4·§9(P0).
"""
from __future__ import annotations

from twin.sim.pulse_calibrate import (
    build_search_space,
    calibrate,
    synthetic_physio,
    weighted_rmse,
)


def _sim(params):
    return synthetic_physio(params)


def test_recovers_known_hemorrhage():
    """알려진 출혈 insult → 목표 vitals → 캘리브가 근사 복원·수렴."""
    target = synthetic_physio({"hemorrhage": 0.5})
    r = calibrate(target, _sim, conditions=["hemorrhagic shock"])
    assert r["converged"] is True
    assert r["calibrated"] is True
    assert abs(r["params"]["hemorrhage"] - 0.5) < 0.1
    # 재현 vitals가 목표에 허용오차 내.
    assert abs(r["achieved"]["hr"] - target["hr"]) <= 5.0
    assert abs(r["achieved"]["map"] - target["map"]) <= 5.0


def test_recovers_multi_lever_infection_resp():
    """감염+호흡 복합 insult 복원(폐렴 조건 → infection·resp 레버 활성)."""
    truth = {"infection": 0.4, "resp": 0.6}
    target = synthetic_physio(truth)
    r = calibrate(target, _sim, conditions=["pneumonia", "respiratory failure"])
    assert r["converged"] is True
    assert set(r["levers"]) == {"infection", "resp"}
    assert abs(r["params"]["infection"] - 0.4) < 0.15
    assert abs(r["params"]["resp"] - 0.6) < 0.15


def test_condition_constrains_search_space():
    """문제목록이 활성 레버를 제약(비유일성 완화·plan §3)."""
    assert set(build_search_space(["sepsis"]).keys()) == {"infection"}
    assert set(build_search_space(["출혈"]).keys()) == {"hemorrhage"}
    assert set(build_search_space(["COPD exacerbation"]).keys()) == {"resp"}
    # 힌트 없음 → 일반 레버(출혈+감염).
    assert set(build_search_space([]).keys()) == {"hemorrhage", "infection"}


def test_non_convergence_falls_back():
    """도달 불가 목표(레버로 만들 수 없는 SpO₂) → calibrated=False 폴백."""
    # 출혈 조건만 활성 → resp 레버 없음 → SpO₂ 80은 도달 불가.
    target = {"hr": 90.0, "map": 75.0, "spo2": 80.0, "rr": 14.0}
    r = calibrate(target, _sim, conditions=["hemorrhage"])
    assert r["converged"] is False
    assert r["calibrated"] is False
    # 폴백 신호가 명확(잔차 표면화).
    assert "spo2" in r["perChannel"]


def test_deterministic():
    """동일 입력 → 동일 캘리브(V&V 재현성 전제·plan §7)."""
    target = synthetic_physio({"infection": 0.3})
    a = calibrate(target, _sim, conditions=["sepsis"])
    b = calibrate(target, _sim, conditions=["sepsis"])
    assert a == b


def test_eval_budget_respected():
    """평가 상한 초과 금지(비싼 sim 방어·plan §3·§8)."""
    target = synthetic_physio({"infection": 0.2, "resp": 0.2})
    r = calibrate(target, _sim, conditions=["pneumonia", "hypoxia"], max_evals=40)
    assert r["evals"] <= 40


def test_weighted_rmse_skips_missing_channels():
    """목표에 없는 채널(None)은 목적함수에서 제외."""
    sim = {"hr": 80.0, "map": 90.0, "spo2": 98.0, "rr": 14.0}
    full = weighted_rmse(sim, {"hr": 80.0, "map": 90.0, "spo2": 98.0, "rr": 14.0})
    partial = weighted_rmse(sim, {"hr": 80.0, "map": None, "spo2": None, "rr": None})
    assert full == 0.0
    assert partial == 0.0  # 완벽 매칭 채널만 → 0
    # 불일치 채널만 남기면 오차 발생.
    off = weighted_rmse(sim, {"hr": 100.0, "map": None, "spo2": None, "rr": None})
    assert off > 0.0
