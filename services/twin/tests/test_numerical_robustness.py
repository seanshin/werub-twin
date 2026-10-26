"""수치 견고성 — 결정 엔진(forecast HW·backtest·스윕)의 퇴화 입력 안전성.

운영 의사결정(포화 알림·용량/인력 권고)을 구동하는 수치 코어는 비정상이지만
실제로 발생하는 입력(빈 데이터·평탄/영 시리즈·짧은 학습·영 홀드아웃)에서
NaN/inf/음수/크래시 없이 '안전하게' 동작해야 함. 위험엔진 검증의 운영판.
"""
import numpy as np

from twin.forecast import (
    HORIZON_BINS,
    SEASON,
    backtest_mape,
    holt_winters_forecast,
    naive_forecast,
)


def _finite(a) -> bool:
    return bool(np.all(np.isfinite(a)))


# ─────────────────────────────────────────────────────────────
# Holt-Winters — 퇴화 입력에서 유한·정형
# ─────────────────────────────────────────────────────────────
def test_hw_finite_on_degenerate_inputs():
    """영·평탄·램프·노이즈·계단 시리즈 모두 유한 예측(NaN/inf 없음)."""
    n = SEASON * 3
    series = {
        "zeros": np.zeros(n),
        "constant": np.full(n, 7.0),
        "ramp": np.linspace(0, 10, n),
        "noisy": np.abs(np.sin(np.arange(n) / 5.0)) + 0.1 * (np.arange(n) % 3),
        "step": np.concatenate([np.zeros(n // 2), np.ones(n - n // 2)]),
    }
    for name, y in series.items():
        fc, resid = holt_winters_forecast(y)
        assert len(fc) == HORIZON_BINS, name
        assert _finite(fc) and _finite(resid), f"{name} produced non-finite"


def test_hw_zeros_forecast_zeros():
    fc, _ = holt_winters_forecast(np.zeros(SEASON * 3))
    assert np.allclose(fc, 0.0, atol=1e-6)


def test_hw_horizon_shape_invariant():
    y = np.full(SEASON * 3, 1.0)
    for h in (1, 12, 48, 200):
        fc, _ = holt_winters_forecast(y, horizon=h)
        assert len(fc) == h and _finite(fc)


def test_hw_below_season_falls_back_to_naive():
    """시즌 미만 → naive 폴백(IndexError 차단, M2 자기방어). 평탄 예측·유한."""
    y = np.array([1.0, 2.0, 3.0, 4.0])      # << SEASON
    fc, resid = holt_winters_forecast(y)
    assert len(fc) == HORIZON_BINS and _finite(fc)
    assert np.allclose(fc, float(np.mean(y[-8:])))   # naive = 최근 이동평균


# ─────────────────────────────────────────────────────────────
# naive_forecast — 빈/단일 입력
# ─────────────────────────────────────────────────────────────
def test_naive_empty_input_safe():
    """빈 시리즈도 크래시 없이 0 예측(정형 horizon)."""
    fc, resid = naive_forecast(np.array([]))
    assert len(fc) == HORIZON_BINS and np.allclose(fc, 0.0)
    assert _finite(resid)


def test_naive_single_point():
    fc, _ = naive_forecast(np.array([3.5]))
    assert len(fc) == HORIZON_BINS and np.allclose(fc, 3.5)


# ─────────────────────────────────────────────────────────────
# backtest_mape — 데이터 부족·영 홀드아웃(0 나눗셈 방지)
# ─────────────────────────────────────────────────────────────
def test_backtest_mape_none_when_insufficient():
    """3*SEASON 미만 → None(거짓 정확도 표기 방지)."""
    assert backtest_mape(np.full(SEASON * 2, 1.0)) is None


def test_backtest_mape_finite_and_nonneg():
    y = np.abs(np.sin(np.arange(SEASON * 4) / 7.0)) + 1.0
    m = backtest_mape(y)
    assert m is not None and np.isfinite(m) and m >= 0.0


def test_backtest_mape_zero_holdout_no_nan():
    """홀드아웃이 0이어도 분모 바닥(1e-6)으로 NaN/inf 없이 유한."""
    y = np.zeros(SEASON * 4)
    m = backtest_mape(y)
    assert m is not None and np.isfinite(m)


# ─────────────────────────────────────────────────────────────
# 운영 스윕 — 빈 후보 리스트 graceful
# ─────────────────────────────────────────────────────────────
def test_er_sweep_empty_servers_list_safe():
    """후보 인력 0개 → 추천 None, 크래시·예외 없음."""
    from twin.sim.des import run_er_sweep
    r = run_er_sweep(arrival_per_hour=4.0, service_min_mean=20.0, servers_list=[])
    assert r["results"] == [] and r["recommended"] is None
