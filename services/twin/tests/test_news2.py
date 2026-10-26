"""NEWS2 (RCP 2017) 조기경보 — 결정적 표준 점수 검증."""
from twin.risk.news2 import news2_score


def _full(**over):
    base = dict(respiratory_rate=18, spo2=98, on_oxygen=False, systolic_bp=120,
                pulse=70, temperature=37.0, consciousness="A")
    return news2_score(**{**base, **over})


def test_normal_vitals_score_zero_low():
    r = _full()
    assert r["total"] == 0 and r["band"] == "low" and r["redFlag"] is False


def test_respiratory_rate_boundaries():
    assert _full(respiratory_rate=8)["subscores"]["respiratory_rate"] == 3
    assert _full(respiratory_rate=9)["subscores"]["respiratory_rate"] == 1
    assert _full(respiratory_rate=12)["subscores"]["respiratory_rate"] == 0
    assert _full(respiratory_rate=20)["subscores"]["respiratory_rate"] == 0
    assert _full(respiratory_rate=24)["subscores"]["respiratory_rate"] == 2
    assert _full(respiratory_rate=25)["subscores"]["respiratory_rate"] == 3


def test_spo2_scale1_boundaries():
    assert _full(spo2=96)["subscores"]["spo2"] == 0
    assert _full(spo2=95)["subscores"]["spo2"] == 1
    assert _full(spo2=93)["subscores"]["spo2"] == 2
    assert _full(spo2=91)["subscores"]["spo2"] == 3


def test_oxygen_supplement_adds_two():
    assert _full(on_oxygen=True)["subscores"]["oxygen"] == 2
    assert _full(on_oxygen=False)["subscores"]["oxygen"] == 0


def test_sbp_boundaries():
    assert _full(systolic_bp=90)["subscores"]["systolic_bp"] == 3
    assert _full(systolic_bp=100)["subscores"]["systolic_bp"] == 2
    assert _full(systolic_bp=110)["subscores"]["systolic_bp"] == 1
    assert _full(systolic_bp=150)["subscores"]["systolic_bp"] == 0
    assert _full(systolic_bp=220)["subscores"]["systolic_bp"] == 3


def test_pulse_boundaries():
    assert _full(pulse=40)["subscores"]["pulse"] == 3
    assert _full(pulse=50)["subscores"]["pulse"] == 1
    assert _full(pulse=90)["subscores"]["pulse"] == 0
    assert _full(pulse=110)["subscores"]["pulse"] == 1
    assert _full(pulse=130)["subscores"]["pulse"] == 2
    assert _full(pulse=131)["subscores"]["pulse"] == 3


def test_temperature_boundaries():
    assert _full(temperature=35.0)["subscores"]["temperature"] == 3
    assert _full(temperature=36.0)["subscores"]["temperature"] == 1
    assert _full(temperature=37.0)["subscores"]["temperature"] == 0
    assert _full(temperature=38.5)["subscores"]["temperature"] == 1
    assert _full(temperature=39.5)["subscores"]["temperature"] == 2


def test_consciousness_non_alert_scores_three():
    assert _full(consciousness="C")["subscores"]["consciousness"] == 3   # Confusion
    assert _full(consciousness="A")["subscores"]["consciousness"] == 0


def test_aggregate_high_band():
    # RR22(2)+SpO2 93(2)+O2(2)+SBP95(2)+pulse115(2)+temp38.5(1)+alert(0) = 11 → high
    r = _full(respiratory_rate=22, spo2=93, on_oxygen=True, systolic_bp=95,
              pulse=115, temperature=38.5)
    assert r["total"] == 11 and r["band"] == "high"


def test_single_red_param_escalates_to_medium():
    # 단일 파라미터 3점(RR=8)만 → total 3이지만 redFlag → medium(긴급 검토)
    r = _full(respiratory_rate=8)
    assert r["total"] == 3 and r["redFlag"] is True and r["band"] == "medium"


def test_partial_inputs_invalid_aggregate():
    r = news2_score(respiratory_rate=18, spo2=98)   # SBP/pulse/temp 누락
    assert r["total"] is None
    assert set(r["missing"]) == {"systolic_bp", "pulse", "temperature"}
    assert r["band"] is None
