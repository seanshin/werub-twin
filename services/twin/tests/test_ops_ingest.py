"""ICU/ER/OR 운영확장 인제스트 헬퍼 테스트 (PHI 미저장 보장 포함)."""
from twin.ingest.ops_ingest import _as_list, _news2_high


def test_as_list_variants():
    assert _as_list([1, 2]) == [1, 2]
    assert _as_list({"items": [1]}) == [1]
    assert _as_list({"nope": 1}) == []


def test_news2_high_filter_and_no_phi():
    rows = [
        {"admissionId": "a1", "bedNumber": "ICU-01", "news2Score": 7, "riskLevel": "HIGH", "patientName": "홍길동"},
        {"admissionId": "a2", "bedNumber": "ICU-02", "news2Score": 1, "riskLevel": "LOW", "patientName": "김철수"},
    ]
    h = _news2_high(rows)
    assert len(h) == 1
    assert h[0]["bed"] == "ICU-01" and h[0]["score"] == 7
    # ★ PHI(환자명) 미포함 보장
    assert "patientName" not in h[0] and "홍길동" not in str(h)
