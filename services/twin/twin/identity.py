"""신원 헤더 서명 검증 (A1/A2 근본 방어).

배경: `X-Twin-User`/`X-Twin-Role`은 감사 액터·admin 게이트·RAG 소유자 격리에 쓰이는데, 검증 없는
헤더라 twin-api에 직접 접근 가능한 주체가 `X-Twin-Role: admin`을 자칭할 수 있었다. 웹 프록시는
세션 HMAC 검증 후에만 이 헤더를 주입하나, 백엔드는 그것이 프록시에서 왔는지 위조인지 구별 못했다.

해결: 프록시가 `hmac(twin_api_key, "{uid}.{role}.{exp}")`를 `X-Twin-Sig`로 붙이고, 백엔드가 검증.
무효/부재 서명이면 신원 헤더를 스트립(익명 강등) → 위조 admin 차단. 공격자는 twin_api_key 없이
유효 서명을 만들 수 없다(키를 알면 이미 API 전체 접근이므로 신원 위조는 부차적).

순수 함수라 미들웨어 밖에서 단위 테스트 가능. `twin_api_key`를 서명 키로 재사용(프록시·백엔드 공유).
"""
from __future__ import annotations

import hashlib
import hmac
import time

_IDENTITY_HEADERS = (b"x-twin-user", b"x-twin-role")


def identity_valid(headers, secret: str, now: float | None = None) -> bool:
    """신원 헤더의 서명이 유효한가. 신원 헤더가 아예 없으면 True(익명·검증 불요).

    headers: Starlette Headers 또는 dict-유사(get 지원). secret: 서명 키(twin_api_key).
    """
    uid = headers.get("x-twin-user") or ""
    role = headers.get("x-twin-role") or ""
    if not uid and not role:
        return True                       # 신원 주장 없음 → 스트립 불요
    if not secret:
        return False                      # 키 없으면 검증 불가 → 위조로 간주(fail-closed)
    sig = headers.get("x-twin-sig") or ""
    exp = headers.get("x-twin-exp") or ""
    if not sig or not exp.isdigit():
        return False
    if int(exp) < (now if now is not None else time.time()):
        return False                      # 만료(재전송 공격 창 제한)
    expected = hmac.new(secret.encode(), f"{uid}.{role}.{exp}".encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(sig, expected)


def strip_identity_headers(scope: dict) -> None:
    """ASGI scope에서 신원 헤더(user/role)를 제거 → 다운스트림 Header() 의존성이 못 읽음(익명)."""
    scope["headers"] = [(k, v) for (k, v) in scope.get("headers", [])
                        if k.lower() not in _IDENTITY_HEADERS]
