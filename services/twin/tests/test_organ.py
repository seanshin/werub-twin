"""장기/생체 0D 모델 단위 테스트."""
from twin.sim.organ import (calibrate_cardiac_ap, renal_pk, respiratory_0d,
                            simulate, windkessel)


def test_windkessel_indices():
    r = windkessel(hr=70, stroke_volume=70, R=1.0, C=1.5)
    assert r["systolic"] > r["diastolic"] > 0
    assert r["systolic"] >= r["map"] >= r["diastolic"]
    assert len(r["waveform"]) > 10


def test_higher_resistance_raises_map():
    lo = windkessel(R=1.0)
    hi = windkessel(R=1.6)
    assert hi["map"] > lo["map"]  # 체혈관 저항↑ → MAP↑


def test_dispatch_and_ionic_ap():
    assert simulate("cardiovascular", {})["model"] == "cardiovascular"
    ap = simulate("cardiac_ap", {"stim_period": 1.0, "duration": 6.0})
    assert ap["model"] == "cardiac_ap" and ap["stimuli"] >= 1
    assert "capture_ratio" in ap
    # 검증 이온 모델(LR1) — 생리학적 AP 지표
    assert ap["model_ref"].startswith("Luo-Rudy")
    assert -90 <= ap["v_rest_mv"] <= -80          # 정지막전위 ~ −85mV
    assert 30 <= ap["v_peak_mv"] <= 60            # 오버슈트 ~ +40~50mV
    assert 250 <= ap["apd90_ms"] <= 420           # 1Hz APD90 ~ 360~380ms


def test_cardiac_ap_capture_block_and_restitution():
    """검증 이온 모델의 창발 거동: 정상 1:1 캡처 · 빠른 페이싱 캡처 붕괴 · APD 율의존 단축(restitution)."""
    slow = calibrate_cardiac_ap(60, duration=8.0)
    mid = calibrate_cardiac_ap(120, duration=8.0)
    fast = calibrate_cardiac_ap(170, duration=8.0)   # 교대맥/차단 창(alternans window)
    assert slow["calibrated"]["stim_period"] == 1.0
    assert slow["capture_ratio"] == 1.0                    # 정상: 완전 1:1 캡처
    assert fast["capture_ratio"] < 1.0                     # 빠른 페이싱: AP 진폭붕괴로 캡처 손실
    assert mid["apd90_ms"] < slow["apd90_ms"]              # APD restitution(율↑ → APD 단축)


def test_cardiac_ap_calibration_maps_hr():
    c = calibrate_cardiac_ap(120, duration=6.0)
    assert c["calibrated"]["stim_period"] == 0.5  # 60/120
    assert c["measured"]["hr"] == 120


def test_respiratory_ventilation():
    r = respiratory_0d(rr=14, tidal_volume=500, deadspace=150)
    assert round(r["minute_ventilation_lpm"], 1) == 7.0          # 0.5L × 14
    assert r["alveolar_ventilation_lpm"] < r["minute_ventilation_lpm"]  # 사강 제외
    assert r["peak_pressure"] > 0 and len(r["waveform"]) > 10
    # 저탄성 폐 → 첨두압 상승
    stiff = respiratory_0d(rr=14, tidal_volume=500, compliance=25)
    assert stiff["peak_pressure"] > r["peak_pressure"]


def test_renal_pk_egfr_accumulation():
    normal = renal_pk(egfr=90)
    impaired = renal_pk(egfr=20)
    assert impaired["clearance_lph"] < normal["clearance_lph"]   # eGFR↓ → 클리어런스↓
    assert impaired["half_life_h"] > normal["half_life_h"]        # 반감기↑
    assert impaired["accumulation"] > normal["accumulation"]      # 축적↑
    assert impaired["peak_conc"] > 0


def test_dispatch_multi_organ():
    assert simulate("respiratory", {})["model"] == "respiratory"
    assert simulate("renal_pk", {})["model"] == "renal_pk"
