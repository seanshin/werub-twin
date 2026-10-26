"""API 인증 (P0) — Bearer 토큰 또는 X-API-Key 헤더 검증.

보호 라우트(twins/simulations/kpi/health-deps)에 의존성으로 적용.
키 미설정 시 503으로 차단(보안 기본값: fail-closed).
"""
from __future__ import annotations

import secrets

from fastapi import Header, HTTPException

from .config import settings


def require_api_key(
    authorization: str | None = Header(default=None),
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> None:
    if not settings.twin_api_key:
        raise HTTPException(
            status_code=503,
            detail={"error": {"code": "API_KEY_NOT_CONFIGURED", "message": "TWIN_API_KEY 미설정"}},
        )
    provided: str | None = None
    if authorization and authorization.lower().startswith("bearer "):
        provided = authorization[7:].strip()
    elif x_api_key:
        provided = x_api_key.strip()
    if not provided or not secrets.compare_digest(provided, settings.twin_api_key):
        raise HTTPException(
            status_code=401,
            detail={"error": {"code": "UNAUTHENTICATED", "message": "API 키가 없거나 유효하지 않음"}},
        )
