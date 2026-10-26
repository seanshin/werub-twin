"""외부 서비스 에러 일반화 (보안 M1) — 하류(HIS/PACS/AI) 예외 본문을 응답에 노출하지 않는다.

하류 에러 메시지에 환자 식별자·내부 경로가 담길 수 있어 PHI/정보 누출 위험.
→ 응답은 일반화된 코드/메시지만, 상세는 서버 로그에만 기록.
"""
from __future__ import annotations

import logging

from fastapi import HTTPException

from .log_scrub import scrub

_log = logging.getLogger("twin")


def ext_error(code: str, e: Exception, status: int = 502,
              message: str = "외부 서비스 처리 오류") -> HTTPException:
    """상세는 서버 로그에, 응답에는 일반 메시지만. raise ext_error(...) 형태로 사용.

    하류 예외 본문에 환자 식별자가 담길 수 있어 예외 타입 + 스크럽된 메시지만 기록(INV-TEL-01).
    """
    _log.warning("ext_error code=%s type=%s: %s", code, type(e).__name__, scrub(str(e)[:200]))
    return HTTPException(status_code=status, detail={"error": {"code": code, "message": message}})
