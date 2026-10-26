"""환자 인제스트 헬퍼 단위 테스트 (PHI 변환·AI 폴백, HIS 무호출)."""
from datetime import datetime, timedelta, timezone

from twin.ingest import patient_ingest as P


def test_sex_mapping():
    assert P._sex("MALE") == "M"
    assert P._sex("female") == "F"
    assert P._sex(None) == "U"


def test_age_from_dob():
    dob = (datetime.now(timezone.utc) - timedelta(days=365 * 40)).isoformat()
    a = P._age(dob)
    assert a is not None and 39 <= a <= 41
    assert P._age(None) is None


def test_days_since():
    d = (datetime.now(timezone.utc) - timedelta(days=5)).isoformat()
    assert P._days_since(d) in (4, 5)
    assert P._days_since(None) == 0


def test_parse_pct():
    assert P._parse_pct("30%+") == 0.3
    assert P._parse_pct(0.45) == 0.45
    assert P._parse_pct(30) == 0.3
    assert P._parse_pct(None) is None


def test_extract_rate():
    r = {"prediction": {"estimated_readmission_rate": "30%+", "disclaimer": "x"}}
    assert P._extract_rate(r, "readmission") == 0.3
    assert P._extract_rate({"prediction": {}}, "readmission") is None


def test_ai_risk_no_data_skips_ai():
    # _ai_risk(ai, age, sex, diagnoses, los_days, prev) — diagnoses 비었거나 age None → AI 미호출
    assert P._ai_risk(None, None, "U", ["x"], 0, {}) == {"aiStatus": "no_data"}  # age None
    assert P._ai_risk(None, 50, "M", [], 3, {}) == {"aiStatus": "no_data"}        # diagnoses []


def test_ai_risk_caching_skips_unchanged_inputs():
    """입력 불변 시 predict 재호출 스킵(캐시) — AI 호출량 급감(rate-limit 회피)."""
    calls = {"n": 0}

    class FakeAI:
        def predict_readmission(self, **k):
            calls["n"] += 1
            return {"prediction": {"estimated_readmission_rate": "20%"}}

        def predict_complication(self, **k):
            calls["n"] += 1
            return {"prediction": {"complications": [{"probability": "high"}]}}

    ai = FakeAI()
    r1 = P._ai_risk(ai, 66, "M", ["angina"], 5, {})        # 캐시 없음 → 호출
    assert r1["aiStatus"] == "ok" and r1.get("aiInputFp")
    assert r1["readmissionRisk"] is not None and r1["complicationRisk"] is not None
    n1 = calls["n"]
    assert n1 == 2

    r2 = P._ai_risk(ai, 66, "M", ["angina"], 5, r1)        # 동일 입력+prev → 캐시 히트
    assert r2["aiStatus"] == "cached" and calls["n"] == n1  # 추가 AI 호출 없음
    assert r2["readmissionRisk"] == r1["readmissionRisk"]

    r3 = P._ai_risk(ai, 66, "M", ["angina"], 6, r1)        # los 변경 → 재호출
    assert r3["aiStatus"] == "ok" and calls["n"] == n1 + 2
