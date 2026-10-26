"""드리프트 탐지 합성 검증 (거버넌스 §5) — PSI 로직 정확성(데이터 무관).

알려진 성질의 합성 분포로 탐지 로직 검증: 동일→PSI≈0(stable), 이동→PSI 큼(significant).
실 운영 가치는 종단 코호트 스냅샷 게이트지만, 탐지 로직은 지금 검증.
"""
import numpy as np

from twin.risk.drift import drift_report, psi, psi_band

RNG = np.random.default_rng(7)


def test_identical_distribution_psi_near_zero():
    """동일 분포 → PSI≈0(stable)."""
    base = RNG.normal(120, 15, 2000).tolist()
    cur = RNG.normal(120, 15, 2000).tolist()
    score = psi(base, cur)
    assert score is not None and score < 0.1 and psi_band(score) == "stable"


def test_shifted_distribution_flags_significant():
    """평균 대폭 이동(예: SBP 120→160) → 유의 드리프트."""
    base = RNG.normal(120, 15, 2000).tolist()
    cur = RNG.normal(160, 15, 2000).tolist()
    score = psi(base, cur)
    assert score is not None and score > 0.25 and psi_band(score) == "significant"


def test_moderate_shift_band():
    """소폭 이동 → moderate 대역 진입(경계는 분포 의존, 단조 증가 확인)."""
    base = RNG.normal(120, 15, 3000).tolist()
    near = psi(base, RNG.normal(122, 15, 3000).tolist())
    far = psi(base, RNG.normal(140, 15, 3000).tolist())
    assert near < far                      # 더 많이 이동할수록 PSI↑


def test_psi_insufficient_data_none():
    assert psi([1, 2, 3], [4, 5, 6]) is None   # bins(10) 미만


def test_drift_report_flags_drifted_feature():
    """피처별 리포트 — 이동된 피처만 drifted에 표기."""
    base = {"sbp": RNG.normal(120, 15, 1500).tolist(),
            "egfr": RNG.normal(80, 10, 1500).tolist()}
    cur = {"sbp": RNG.normal(165, 15, 1500).tolist(),     # 드리프트
           "egfr": RNG.normal(80, 10, 1500).tolist()}     # 안정
    rep = drift_report(base, cur)
    assert "sbp" in rep["drifted"] and "egfr" not in rep["drifted"]
    assert rep["features"]["egfr"]["band"] == "stable"
