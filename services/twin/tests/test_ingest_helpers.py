"""인제스트 순수 헬퍼 — 파싱·변환·위험추출. 커버리지 하드닝."""
from twin.ingest.equipment_ingest import _as_list, _parse_dt
from twin.ingest.patient_ingest import (
    _age,
    _complication_risk,
    _days_since,
    _extract_rate,
    _parse_pct,
    _sex,
    _to_utc,
)


def test_sex_normalization():
    assert _sex("male") == "M" and _sex("Female") == "F"
    assert _sex("") == "U" and _sex(None) == "U" and _sex("other") == "U"


def test_parse_pct():
    assert _parse_pct(0.3) == 0.3            # 이미 비율
    assert _parse_pct(30) == 0.3             # 퍼센트 정수
    assert _parse_pct("30%+") == 0.3         # 문자열
    assert _parse_pct(None) is None and _parse_pct("n/a") is None


def test_extract_rate_kind_priority():
    r = {"prediction": {"estimated_readmission_rate": "30%+", "other_risk": "10%"}}
    assert _extract_rate(r, "readmission") == 0.3
    # kind 미스 → rate/risk 폴백
    assert _extract_rate({"prediction": {"some_risk": 50}}, "xyz") == 0.5
    assert _extract_rate({"prediction": {}}, "readmission") is None


def test_complication_risk_max():
    r = {"prediction": {"complications": [{"probability": "low"}, {"probability": "high"}]}}
    assert _complication_risk(r) == 0.7      # max(low 0.15, high 0.7)
    assert _complication_risk({"prediction": {"complications": []}}) is None
    assert _complication_risk("bad") is None


def test_age_and_to_utc():
    assert _to_utc("bad") is None and _to_utc("2026-01-01T00:00:00Z") is not None
    a = _age("1970-01-01")
    assert a is not None and 54 <= a <= 58    # ~2026 기준
    assert _age(None) is None


def test_days_since_future_zero():
    assert _days_since(None) == 0
    assert _days_since("2999-01-01") == 0      # 미래 → max(0)


def test_equipment_as_list_and_parse_dt():
    assert _as_list([1, 2]) == [1, 2]
    assert _as_list({"items": [3]}) == [3] and _as_list({"data": [4]}) == [4]
    assert _as_list("x") == []
    assert _parse_dt("bad") is None and _parse_dt(None) is None
    assert _parse_dt("2026-01-01") is not None
