"""로그 PHI 스크러빙 (INV-TEL-01 처방).

환자 식별자(FHIR Patient ID·DICOM Study UID)가 uvicorn access log의 URL path나
하류(HIS/PACS/AI) 예외 메시지를 통해 서버 로그로 유출되는 것을 소스에서 마스킹한다.
아키텍처 불변식 §7 감사 베이스라인(architecture-invariants-audit-baseline.report §INV-TEL-01)의
유일 BLOCKER 해소. access log를 끄지 않고(운영 관찰성 유지) 식별자만 <redacted> 치환.
"""
from __future__ import annotations

import logging
import re

_REDACT = "<redacted>"

# 알려진 환자 식별자 경로 프리픽스의 다음 세그먼트: /patients/{id}·/patient/{id}·/ward/{id}
_PREFIX_RE = re.compile(r"(/(?:patients?|ward)/)([^/?\s]+)")
# FHIR 참조: Patient/{id} (쿼리·메시지 내)
_REF_RE = re.compile(r"(Patient/)([^/?\s\"'\]}<>&]+)")
# UUID (FHIR 리소스 id) — 위치 무관
_UUID_RE = re.compile(
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
)
# DICOM UID (점 구분 OID, 5+ 그룹) — study/series UID
_OID_RE = re.compile(r"\b\d+(?:\.\d+){4,}\b")


def scrub(text: str) -> str:
    """텍스트에서 환자 식별자 패턴을 <redacted>로 마스킹(멱등)."""
    if not text:
        return text
    text = _PREFIX_RE.sub(rf"\g<1>{_REDACT}", text)
    text = _REF_RE.sub(rf"\g<1>{_REDACT}", text)
    text = _UUID_RE.sub(_REDACT, text)
    text = _OID_RE.sub(_REDACT, text)
    return text


class MessageScrubFilter(logging.Filter):
    """일반 로거용 — 렌더된 메시지를 스크럽(twin·uvicorn.error 등)."""

    def filter(self, record: logging.LogRecord) -> bool:  # noqa: A003
        try:
            msg = record.getMessage()
        except Exception:
            return True
        scrubbed = scrub(msg)
        if scrubbed != msg:
            record.msg = scrubbed
            record.args = ()
        return True


class AccessLogScrubFilter(logging.Filter):
    """uvicorn.access용 — full path 인자(args[2])만 스크럽(AccessFormatter 호환)."""

    def filter(self, record: logging.LogRecord) -> bool:  # noqa: A003
        args = record.args
        if isinstance(args, tuple) and len(args) == 5 and isinstance(args[2], str):
            scrubbed = scrub(args[2])
            if scrubbed != args[2]:
                record.args = (args[0], args[1], scrubbed, args[3], args[4])
        return True


_installed = False


def install_log_scrubbers() -> None:
    """uvicorn.access + 앱 로거에 PHI 스크러버 부착. 서버 startup에서 1회(멱등).

    uvicorn 로깅 설정 완료(startup) 이후 호출해야 access 로거에 확실히 부착된다.
    """
    global _installed
    if _installed:
        return
    logging.getLogger("uvicorn.access").addFilter(AccessLogScrubFilter())
    msg = MessageScrubFilter()
    for name in ("twin", "uvicorn", "uvicorn.error"):
        logging.getLogger(name).addFilter(msg)
    for h in list(logging.getLogger().handlers):
        h.addFilter(msg)
    _installed = True
