"""로그 PHI 스크러빙 회귀 테스트 (INV-TEL-01)."""
import logging

from twin.log_scrub import AccessLogScrubFilter, MessageScrubFilter, scrub

_UUID = "00000000-0000-4000-a000-000000d00003"


def test_scrub_masks_patient_path():
    assert scrub(f"/api/v1/patients/{_UUID}/clinical") == "/api/v1/patients/<redacted>/clinical"


def test_scrub_masks_ward_and_patient_prefix():
    # /ward/{id}·/patient/{id} 구조도 마스킹 (organ·imaging 라우터)
    assert scrub("/api/v1/organ/ward/abc123") == "/api/v1/organ/ward/<redacted>"
    assert scrub("/api/v1/imaging/patient/xyz789") == "/api/v1/imaging/patient/<redacted>"


def test_scrub_masks_fhir_ref():
    assert scrub(f"subject=Patient/{_UUID}") == "subject=Patient/<redacted>"
    assert scrub("고위험 환자: Patient/p123 위험 악화") == "고위험 환자: Patient/<redacted> 위험 악화"


def test_scrub_masks_uuid_and_dicom_uid():
    assert scrub("id=550e8400-e29b-41d4-a716-446655440000 done") == "id=<redacted> done"
    assert scrub("study 1.2.840.113619.2.55.3.1234 staged") == "study <redacted> staged"


def test_scrub_leaves_non_identifiers():
    # 리스트 엔드포인트·일반 단어는 무변경 (과다 마스킹 방지)
    assert scrub("GET /api/v1/patients HTTP/1.1 200") == "GET /api/v1/patients HTTP/1.1 200"
    assert scrub("labs clinical overview risk-projection") == "labs clinical overview risk-projection"


def test_access_filter_scrubs_path_arg_only():
    f = AccessLogScrubFilter()
    rec = logging.LogRecord(
        "uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d',
        ("127.0.0.1:51000", "GET", f"/api/v1/patients/{_UUID}/labs", "1.1", 200), None,
    )
    assert f.filter(rec) is True
    assert rec.args[2] == "/api/v1/patients/<redacted>/labs"
    # 다른 인자(클라이언트·메서드·상태)는 보존
    assert rec.args[0] == "127.0.0.1:51000" and rec.args[1] == "GET" and rec.args[4] == 200


def test_message_filter_scrubs_downstream_error():
    f = MessageScrubFilter()
    rec = logging.LogRecord(
        "twin", logging.WARNING, "", 0,
        "ext_error code=%s: %s", ("HIS_FHIR_ERROR", f"not found Patient/{_UUID}"), None,
    )
    assert f.filter(rec) is True
    out = rec.getMessage()
    assert "<redacted>" in out and _UUID not in out
