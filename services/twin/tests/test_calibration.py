"""HIS→DES 캘리브레이션 파싱 단위 테스트 (HIS 호출 없이 순수 함수)."""
from twin.sim.calibration import _arrival_per_hour, _los_hours


def test_arrival_per_hour_from_daily_trends():
    tr = {"totalAdmissions": 5,
          "dailyTrends": [{"date": "2026-05-18", "admissions": 2},
                          {"date": "2026-05-22", "admissions": 3}]}
    # span = (22-18)+1 = 5일, total = 5 → 1/일 → /24
    assert round(_arrival_per_hour(tr), 6) == round(5 / 5 / 24, 6)


def test_arrival_none_when_empty():
    assert _arrival_per_hour({"dailyTrends": []}) is None


def test_los_hours_from_avg_stay_days():
    assert _los_hours({"avgStayDays": 3}, None) == 72.0


def test_er_staffing_calibration(monkeypatch):
    from twin.sim import calibration as C

    class FakeHis:
        def emergency_analytics(self):
            return {"avgTreatmentTime": 120, "totalPatients": 24}

        def emergency_stats(self):
            return {"total": 12, "current": 8}

    monkeypatch.setattr(C, "HISClient", lambda: FakeHis())
    params, meta = C.calibrate("er_staffing")
    assert params["er_service_min_mean"] == 120.0
    assert params["er_arrival_per_hour"] == 1.0  # total 12 / 12h
    assert meta["defaulted"] == []


def test_los_hours_none_without_data():
    # avgStayDays 0 + HIS None → 폴백 실패 → None (비치명적)
    class _DummyHis:
        def active_admissions(self):
            return []

    assert _los_hours({"avgStayDays": 0}, _DummyHis()) is None


def test_arrival_per_hour_single_date():
    # 날짜 1개 → span=1 (line 30 분기)
    tr = {"dailyTrends": [{"date": "2026-05-18", "admissions": 6}]}
    assert round(_arrival_per_hour(tr), 6) == round(6 / 1 / 24, 6)


def test_arrival_per_hour_total_admissions_fallback():
    # daily admissions 합 0 → totalAdmissions 폴백, 날짜는 존재
    tr = {"totalAdmissions": 24,
          "dailyTrends": [{"date": "2026-05-18"}, {"date": "2026-05-19"}]}
    # span = (19-18)+1 = 2일, total = 24 → 12/일 → /24 = 0.5/h
    assert round(_arrival_per_hour(tr), 6) == round(24 / 2 / 24, 6)


def test_los_hours_from_active_admissions_fallback():
    # avgStayDays 없음 → active_admissions 의 현재 재원시간 평균 (line 44-51)
    class _His:
        def active_admissions(self):
            return [{"admitDate": "2020-01-01T00:00:00Z"},      # tz-aware Z
                    {"admittedAt": "2020-01-01T00:00:00"}]       # naive + 대체 키

    los = _los_hours({}, _His())
    assert los is not None and los > 0


def test_los_hours_skips_entries_without_dates():
    # admitDate/admittedAt 둘 다 없는 항목은 건너뜀 → 유효 항목 없으면 None
    class _His:
        def active_admissions(self):
            return [{"patientId": "x"}, {}]

    assert _los_hours({}, _His()) is None


def test_los_hours_exception_is_non_fatal():
    # active_admissions 예외 → 폴백 실패 → None (비치명적, line 52-53)
    class _His:
        def active_admissions(self):
            raise RuntimeError("HIS down")

    assert _los_hours({}, _His()) is None


def _full_his(**overrides):
    """비-ER calibrate 경로용 FakeHis 빌더."""
    defaults = {
        "bed_status": {"total": 30},
        "admission_trends": {"avgStayDays": 4, "totalAdmissions": 10,
                             "dailyTrends": [{"date": "2026-05-01", "admissions": 5},
                                             {"date": "2026-05-05", "admissions": 5}]},
        "active_admissions": [],
    }
    defaults.update(overrides)

    class _His:
        def bed_status(self):
            v = defaults["bed_status"]
            if isinstance(v, Exception):
                raise v
            return v

        def admission_trends(self):
            v = defaults["admission_trends"]
            if isinstance(v, Exception):
                raise v
            return v

        def active_admissions(self):
            return defaults["active_admissions"]

    return _His()


def test_calibrate_main_happy(monkeypatch):
    from twin.sim import calibration as C

    monkeypatch.setattr(C, "HISClient", lambda: _full_his())
    params, meta = C.calibrate("ward_capacity")
    assert params["num_beds"] == 30
    # span=(5-1)+1=5일, total=10 → 2/일 /24
    assert params["arrival_per_hour"] == round(10 / 5 / 24, 4)
    assert params["los_hours_mean"] == 96.0  # avgStayDays 4 * 24
    assert meta["derived"]["arrival_per_day"] == round(10 / 5, 3)
    assert meta["defaulted"] == []


def test_calibrate_main_all_defaulted(monkeypatch):
    from twin.sim import calibration as C

    his = _full_his(bed_status={"total": 0},
                    admission_trends={"dailyTrends": []})
    monkeypatch.setattr(C, "HISClient", lambda: his)
    params, meta = C.calibrate("ward_capacity")
    assert params == {}
    assert set(meta["defaulted"]) == {"num_beds", "arrival_per_hour", "los_hours_mean"}


def test_calibrate_main_exceptions_non_fatal(monkeypatch):
    from twin.sim import calibration as C

    his = _full_his(bed_status=RuntimeError("beds fail"),
                    admission_trends=RuntimeError("trends fail"))
    monkeypatch.setattr(C, "HISClient", lambda: his)
    params, meta = C.calibrate("ward_capacity")
    assert params == {}
    assert "num_beds" in meta["defaulted"]
    assert "arrival_per_hour" in meta["defaulted"]
    assert "los_hours_mean" in meta["defaulted"]


def test_er_staffing_all_defaulted(monkeypatch):
    from twin.sim import calibration as C

    class _His:
        def emergency_analytics(self):
            return {}

        def emergency_stats(self):
            return {}

    monkeypatch.setattr(C, "HISClient", lambda: _His())
    params, meta = C.calibrate("er_staffing")
    assert params == {}
    assert set(meta["defaulted"]) == {"er_service_min_mean", "er_arrival_per_hour"}


def test_er_staffing_exception_non_fatal(monkeypatch):
    from twin.sim import calibration as C

    class _His:
        def emergency_analytics(self):
            raise RuntimeError("ER analytics down")

        def emergency_stats(self):
            return {}

    monkeypatch.setattr(C, "HISClient", lambda: _His())
    params, meta = C.calibrate("er_staffing")
    assert params == {}
    assert set(meta["defaulted"]) == {"er_service_min_mean", "er_arrival_per_hour"}
