"""HIS/AI/Orthanc 클라이언트 공용 — 경로 세그먼트 안전 검증(보안 H3)."""
import re

_SAFE_SEG = re.compile(r"^[A-Za-z0-9._-]{1,128}$")


def safe_seg(value: str) -> str:
    """URL 경로에 삽입되는 식별자(FHIR id·DICOM UID) 화이트리스트 검증.

    `/`·`..`·인코딩 문자·공백 등을 거부해 경로 조작(traversal)·주입을 차단한다.
    위반 시 ValueError → 호출 라우터가 일반 오류로 처리(요청 거부).
    """
    if not isinstance(value, str) or ".." in value or not _SAFE_SEG.fullmatch(value):
        raise ValueError(f"unsafe path segment: {value!r}")
    return value
