"""예측 DES 단위 테스트 (결정성·시나리오 효과)."""
from twin.sim.des import run_simulation


def test_bed_capacity_deterministic():
    p = {"num_beds": 100, "arrival_per_hour": 4.0, "los_hours_mean": 72, "horizon_hours": 168}
    r1 = run_simulation("bed_capacity", dict(p))
    r2 = run_simulation("bed_capacity", dict(p))
    assert r1["scenario"]["kpi"] == r2["scenario"]["kpi"]  # seed 고정 → 결정적


def test_add_beds_reduces_wait():
    base = {"num_beds": 50, "arrival_per_hour": 1.0, "los_hours_mean": 72, "horizon_hours": 336}
    r = run_simulation("bed_capacity", {**base, "add_beds": 50}, baseline=base)
    assert "delta" in r and "avg_admission_wait_hours" in r["delta"]
    # 병상 증설 → 평균 대기 감소(≤0)
    assert r["delta"]["avg_admission_wait_hours"] <= 0


def test_er_sweep_monotonic_and_recommends():
    from twin.sim.des import run_er_sweep
    out = run_er_sweep(arrival_per_hour=3.0, service_min_mean=40.0,
                       servers_list=[2, 4, 6], horizon_hours=336, sla_p95_min=60.0)
    assert len(out["results"]) == 3
    p = [r["er_p95_wait_min"] for r in out["results"]]
    assert p[0] >= p[-1]  # 인력↑ → p95 대기↓ 경향
    assert out["recommended"] is not None


def test_bed_sweep_recommends():
    from twin.sim.des import run_bed_sweep
    out = run_bed_sweep(arrival_per_hour=1.0, los_hours_mean=72.0,
                        beds_list=[20, 40, 60], horizon_hours=336, sla_wait_h=4.0)
    assert len(out["results"]) == 3
    w = [r["avg_admission_wait_hours"] for r in out["results"]]
    assert w[0] >= w[-1]  # 병상↑ → 대기↓ 경향
    assert out["recommended"] is not None


def test_er_staffing_kpi_keys():
    r = run_simulation("er_staffing", {"er_servers": 3, "er_arrival_per_hour": 3, "horizon_hours": 168})
    kpi = r["scenario"]["kpi"]
    assert "er_avg_wait_min" in kpi and "er_p95_wait_min" in kpi
