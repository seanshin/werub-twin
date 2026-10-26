"""Luo-Rudy 1991 이온 모델 검증 — Myokit lr-1991.mmt 이식 정확성(문헌값 회귀).

검증 기준(1Hz 페이싱): V_rest −84.4mV·V_peak +48mV·APD90 ~379ms·dVdt_max ~376mV/ms
(LR1 문헌·Myokit 익스포트 정지전위 정확 일치). 이식 오류 회귀 게이트.
"""
from twin.sim.cardiac_lr1 import simulate_ap


def test_lr1_reference_ap_1hz():
    """1Hz 페이싱 참조 AP — 문헌값 정합(이식 정확성 게이트)."""
    r = simulate_ap(bcl_ms=1000, beats=4)
    assert -85.0 <= r["v_rest_mv"] <= -83.5        # 정지막전위 ~ −84.5mV(초기조건)
    assert 40.0 <= r["v_peak_mv"] <= 55.0          # 오버슈트
    assert 350.0 <= r["apd90_ms"] <= 400.0         # APD90 ~379ms
    assert 250.0 <= r["dvdt_max_mv_ms"] <= 450.0   # 빠른 나트륨 upstroke
    assert r["captured"] == r["beats"]             # 정상률 완전 캡처


def test_lr1_apd_restitution():
    """APD90 율의존 단축(restitution) — 재분극 예비 감소(부정맥 취약)."""
    slow = simulate_ap(bcl_ms=1000, beats=4)["apd90_ms"]
    faster = simulate_ap(bcl_ms=500, beats=6)["apd90_ms"]
    assert faster < slow                            # 빠른 율 → APD 단축


def test_lr1_rate_dependent_capture_loss():
    """빠른 페이싱(BCL 350ms, 교대맥 창) → AP 진폭붕괴로 캡처 손실(전파차단 신호)."""
    r = simulate_ap(bcl_ms=350, beats=6)
    assert r["captured"] < r["beats"]               # 일부 박동 전파 임계(+10mV) 미달


def test_lr1_waveform_preserves_peak():
    """표시 파형이 날카로운 upstroke 피크를 보존(다운샘플 aliasing 방지)."""
    r = simulate_ap(bcl_ms=1000, beats=4)
    assert max(r["waveform"]) >= 40.0               # 피크 보존(단순 stride면 +14로 잘림)
    assert min(r["waveform"]) <= -80.0              # 정지전위 포함


def test_ep_stability_normal_rate_stable():
    """정상 심박(70bpm) → 안정(1:1 캡처·교대맥 없음). 초기 과도상태 교대맥 오탐 없음."""
    from twin.sim.cardiac_lr1 import ep_stability
    r = ep_stability(70)
    assert r["band"] == "stable"
    assert r["capture_ratio"] == 1.0 and r["alternans"] is False
    assert 300 <= r["apd90_ms"] <= 400 and r["diastolic_interval_ms"] > 0


def test_ep_stability_tachy_high_vulnerability():
    """병적 빈맥(180bpm) → 취약(캡처손실/교대맥 = 부정맥 기질)."""
    from twin.sim.cardiac_lr1 import ep_stability
    r = ep_stability(180)
    assert r["band"] == "high"
    assert r["capture_ratio"] < 1.0 or r["alternans"] is True


def test_ep_stability_monotone_di():
    """확장기간격은 심박↑에 따라 단축(재분극 예비 감소)."""
    from twin.sim.cardiac_lr1 import ep_stability
    assert ep_stability(60)["diastolic_interval_ms"] > ep_stability(120)["diastolic_interval_ms"]
