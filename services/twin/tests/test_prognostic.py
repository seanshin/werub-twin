"""예후 메트릭 합성 검증 (plan §7.1) — 메트릭 코드가 *진실을 진실로* 산출하는지.

실 예후 데이터 없이도 메트릭 함수 정확성을 알려진 성질의 합성 코호트로 증명:
완전보정→slope≈1, 무작위→C≈0.5, 완전판별→C≈1, 과대예측→slope<1·in-large>0.
데이터(또는 외부 코호트) 도착 전 P0 보증.
"""
import numpy as np

from twin.risk.prognostic import (
    brier_score,
    calibration_in_the_large,
    calibration_slope,
    decile_calibration,
    evaluate,
    harrell_c,
)

RNG = np.random.default_rng(42)   # 결정적


# ─────────────────────────────────────────────────────────────
# 보정도 — 완전보정 / 과대예측
# ─────────────────────────────────────────────────────────────
def test_perfect_calibration_slope_near_one():
    """obs ~ Bernoulli(pred) (완전보정) → slope≈1.0, in-the-large≈0."""
    pred = RNG.uniform(0.01, 0.99, 8000)
    obs = (RNG.uniform(size=pred.size) < pred).astype(float)
    assert abs(calibration_in_the_large(pred, obs)) < 0.02
    assert abs(calibration_slope(pred, obs) - 1.0) < 0.15


def test_systematic_overprediction_detected():
    """관측 발생률이 예측의 절반(과대예측) → in-the-large>0, slope<1."""
    pred = RNG.uniform(0.05, 0.95, 8000)
    obs = (RNG.uniform(size=pred.size) < pred / 2).astype(float)
    assert calibration_in_the_large(pred, obs) > 0.05    # 과대예측 양수
    assert calibration_slope(pred, obs) < 1.0


def test_underprediction_negative_in_the_large():
    pred = RNG.uniform(0.01, 0.4, 6000)
    obs = (RNG.uniform(size=pred.size) < np.clip(pred * 1.8, 0, 1)).astype(float)
    assert calibration_in_the_large(pred, obs) < 0       # 과소예측 음수


def test_calibration_slope_degenerate_returns_none():
    """단일 클래스(전부 0) → slope 산출 불가 None(거짓값 금지)."""
    assert calibration_slope(np.array([0.2, 0.3, 0.4]), np.array([0.0, 0.0, 0.0])) is None


# ─────────────────────────────────────────────────────────────
# 판별도 — Harrell C
# ─────────────────────────────────────────────────────────────
def test_random_predictor_c_near_half():
    """위험이 결과와 무관 → C≈0.5."""
    n = 1500
    time = RNG.uniform(1, 100, n)
    event = np.ones(n)
    risk = RNG.uniform(size=n)              # 무작위
    assert abs(harrell_c(risk, time, event) - 0.5) < 0.05


def test_perfect_discrimination_c_near_one():
    """짧은 생존이 정확히 높은 위험(완전 순위일치) → C≈1.0."""
    n = 800
    time = np.linspace(1, 100, n)
    event = np.ones(n)
    risk = -time                            # 시간↑ → 위험↓ (짧은 생존=고위험)
    assert harrell_c(risk, time, event) > 0.99


def test_inverted_risk_c_near_zero():
    """위험을 거꾸로 → C≈0(완전 불일치)."""
    n = 800
    time = np.linspace(1, 100, n)
    event = np.ones(n)
    risk = time                             # 시간↑ → 위험↑ (반대)
    assert harrell_c(risk, time, event) < 0.01


def test_harrell_c_respects_censoring():
    """검열(event=0)은 비교가능 쌍에서 제외 — 검열만 있으면 None."""
    time = np.array([10.0, 20.0, 30.0])
    event = np.array([0.0, 0.0, 0.0])       # 전부 검열
    assert harrell_c(np.array([0.1, 0.2, 0.3]), time, event) is None


# ─────────────────────────────────────────────────────────────
# Brier / decile / evaluate
# ─────────────────────────────────────────────────────────────
def test_brier_bounds():
    obs = (RNG.uniform(size=2000) < 0.5).astype(float)
    assert abs(brier_score(np.full(2000, 0.5), obs) - 0.25) < 0.02   # 무정보 예측≈0.25
    perfect = brier_score(obs, obs)
    assert perfect == 0.0                                            # 완벽 예측=0


def test_decile_monotone_when_calibrated():
    """완전보정 데이터 → 분위 예측평균↑에 따라 관측발생률도 대체로↑."""
    pred = RNG.uniform(0.01, 0.99, 8000)
    obs = (RNG.uniform(size=pred.size) < pred).astype(float)
    tbl = decile_calibration(pred, obs)
    assert len(tbl) == 10
    assert tbl[-1]["obs_rate"] > tbl[0]["obs_rate"]                  # 최상위 분위 > 최하위


def test_evaluate_assembles_all_metrics():
    n = 3000
    pred = RNG.uniform(0.01, 0.99, n)
    obs = (RNG.uniform(size=n) < pred).astype(float)
    time = RNG.uniform(1, 100, n)
    r = evaluate(pred, obs, time=time, event=obs)
    assert r["n"] == n and r["events"] == int(obs.sum())
    assert r["calibration_slope"] is not None and r["harrell_c"] is not None
    assert 0.0 <= r["brier"] <= 1.0 and len(r["deciles"]) == 10
