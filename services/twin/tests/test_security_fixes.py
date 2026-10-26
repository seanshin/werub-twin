"""보안 점검 후속 수정 테스트 (H2 IDOR·H3 경로검증·C1 CDS토큰·M1 에러일반화)."""
import pytest

from twin.clients import safe_seg
from twin.errors import ext_error
from twin.routers.cds import _launch_url


# ── H3: 경로 세그먼트 화이트리스트 ──────────────────────────────
def test_safe_seg_accepts_valid():
    assert safe_seg("P2026-1234") == "P2026-1234"
    assert safe_seg("1.2.840.113619.2") == "1.2.840.113619.2"   # DICOM UID
    assert safe_seg("abc_DEF-1.2") == "abc_DEF-1.2"


@pytest.mark.parametrize("bad", ["../etc/passwd", "a/b", "a..b", "x y", "p;rm", "", "%2e%2e", "a\nb"])
def test_safe_seg_rejects_injection(bad):
    with pytest.raises(ValueError):
        safe_seg(bad)


# ── C1: CDS launch 토큰 — uid 있으면 5-part(개인격리), 없으면 3-part ──
def _tparts(url: str) -> int:
    return len(url.split("?t=")[1].split("."))


def test_cds_token_5part_with_uid():
    assert _tparts(_launch_url("P-1", "drkim")) == 5           # pid.uid.role.exp.sig
    assert _tparts(_launch_url("P-1", "drkim", "doctor")) == 5


def test_cds_token_3part_without_uid():
    assert _tparts(_launch_url("P-1")) == 3                    # pid.exp.sig (조직 폴백)


def test_cds_token_falls_back_when_uid_has_dot():
    # uid에 '.'이 있으면 토큰 파싱이 깨지므로 3-part로 안전 폴백(무결성)
    assert _tparts(_launch_url("P-1", "dr.kim")) == 3
    assert _tparts(_launch_url("P-1", "ok", "weird.role")) == 3


# ── M1: 외부 에러 일반화(상세 미노출) ──────────────────────────
def test_ext_error_hides_detail():
    e = ext_error("AI_ERROR", Exception("환자 홍길동 MRN P-1 내부주소 10.0.0.5"))
    assert e.status_code == 502
    msg = e.detail["error"]["message"]
    assert "홍길동" not in msg and "10.0.0.5" not in msg and "P-1" not in msg
    assert e.detail["error"]["code"] == "AI_ERROR"


# ── H2: worklist IDOR — 타 의료진 코호트는 관리자만 ──────────────
def test_worklist_idor_blocks_other_clinician(client, doctor_headers):
    # 비관리자가 타 의료진 지정 → 403
    r = client.get("/api/v1/patients/worklist?clinician=Practitioner/other", headers=doctor_headers)
    assert r.status_code == 403


def test_worklist_self_and_admin_allowed(client, doctor_headers, admin_headers):
    # 본인(uid=dr.kim) 지정 → 허용
    assert client.get("/api/v1/patients/worklist?clinician=dr.kim", headers=doctor_headers).status_code == 200
    # 관리자는 임의 지정 허용
    assert client.get("/api/v1/patients/worklist?clinician=Practitioner/x", headers=admin_headers).status_code == 200
    # 필터 미지정 → 허용
    assert client.get("/api/v1/patients/worklist", headers=doctor_headers).status_code == 200
