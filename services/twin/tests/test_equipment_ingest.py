"""equipment 인제스트 방어 매핑 단위 테스트 (회귀 안전망)."""
from twin.ingest.equipment_ingest import _as_list, _maintenance_summary, _parse_dt


def test_as_list_variants():
    assert _as_list([1, 2]) == [1, 2]
    assert _as_list({"items": [1]}) == [1]
    assert _as_list({"equipment": [2]}) == [2]
    assert _as_list({"nope": 1}) == []


def test_parse_dt():
    assert _parse_dt("2026-06-01T00:00:00Z").year == 2026
    assert _parse_dt(None) is None
    assert _parse_dt("garbage") is None


def test_maintenance_summary_last_and_failures():
    logs = [
        {"performedAt": "2026-01-01", "type": "정기점검"},
        {"date": "2026-03-01", "description": "고장 수리"},
        {"createdAt": "2026-02-01", "type": "부품 교체"},
    ]
    last, failures = _maintenance_summary(logs)
    assert last is not None and last.month == 3  # 최신 정비일
    assert failures == 2  # "고장 수리" + "부품 교체"(교체 힌트), 정기점검 제외


def test_maintenance_summary_empty():
    last, failures = _maintenance_summary([])
    assert last is None and failures == 0
