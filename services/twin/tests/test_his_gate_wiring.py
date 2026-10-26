"""#5 기기 사용강도 + #7 흡연(twin_vitals) 라이브 결선 — HIS 전달분 소비.

#5: HIS usageSummary → PdM 사용강도 가중. #7: twin_vitals.smokingStatus → 위험엔진.
둘 다 데이터 부재 시 현행(무영향).
"""
from datetime import datetime, timezone

from twin.risk import pdm
from twin.routers.patients import _smoker_from_status

NOW = datetime(2026, 6, 27, tzinfo=timezone.utc)


def _base(**kw):
    return pdm.score(status="WORKING", next_inspection=None, last_maintenance_at=None, now=NOW, **kw)


# ── #5 사용강도 ──
def test_pdm_usage_absent_no_effect():
    assert _base()["usageIntensity"] is None  # 데이터 없으면 None


def test_pdm_usage_raises_risk():
    base = _base()["riskScore"]
    r = _base(usage_hours=2000, usage_sessions=10, usage_weight=0.15, usage_ref_hours=2000)
    assert r["usageIntensity"] == 1.0
    assert round(r["riskScore"] - base, 3) == 0.15  # full weight 가산


def test_pdm_usage_partial_intensity():
    r = _base(usage_hours=1000, usage_sessions=5, usage_weight=0.15, usage_ref_hours=2000)
    assert r["usageIntensity"] == 0.5


def test_pdm_usage_sessions_zero_ignored():
    # 시간은 있으나 sessions=0 → 데이터 없음으로 간주(무영향)
    r = _base(usage_hours=2000, usage_sessions=0, usage_weight=0.15)
    assert r["usageIntensity"] is None


# ── #7 흡연(twin_vitals.smokingStatus) ──
def test_smoker_from_status():
    assert _smoker_from_status("CURRENT") == (True, True)
    assert _smoker_from_status("current") == (True, True)   # 대소문자 무관
    assert _smoker_from_status("FORMER") == (False, True)
    assert _smoker_from_status("NEVER") == (False, True)
    assert _smoker_from_status("UNKNOWN") is None            # 가정 유지
    assert _smoker_from_status(None) is None
    assert _smoker_from_status("") is None
