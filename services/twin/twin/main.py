"""FastAPI 앱 엔트리 (twin-api)."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import __version__
from .audit import install_db_audit_handler, reset_actor, set_actor
from .config import settings
from .log_scrub import install_log_scrubbers
from .routers import (alert_rules, alerts, audit, briefing, cds, health, imaging, knowledge, kpi,
                      metrics, organ, patients, persona, scenarios, simulations, stream, synthea, twins)
from .security import require_api_key

logging.basicConfig(level=settings.twin_log_level)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 스키마는 Alembic이 소유 (컨테이너 command: `alembic upgrade head`)
    install_log_scrubbers()     # access log·예외 로그의 환자 식별자 마스킹 (INV-TEL-01)
    install_db_audit_handler()  # PHI_ACCESS 로그 → audit_logs 영속 (E7)
    if settings.mcp_enabled:
        # MCP-FHIR 질의 서버(/mcp) 세션 매니저 구동 — flag on일 때만(무회귀).
        from .mcp_server import mcp as _mcp_srv
        async with _mcp_srv.session_manager.run():
            yield
    else:
        yield


app = FastAPI(
    title="Medical Digital Twin Service",
    version=__version__,
    description="분리형 디지털 트윈 (ADR-001) — HIS/PACS/AI 소비, 예측 What-if 시뮬레이션",
    lifespan=lifespan,
)

# CORS: 허용 오리진만 (비우면 cross-origin 차단). 동일출처/nginx 프록시는 무관.
_origins = [o.strip() for o in settings.twin_cors_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "X-API-Key", "Content-Type"],
)


# 요청별 actor(uid/role/ip)를 컨텍스트에 세팅 → 감사 핸들러가 PHI_ACCESS 적재 시 사용 (E7)
@app.middleware("http")
async def _audit_actor(request, call_next):
    # 신원 헤더 서명 검증(A1/A2) — 무효 서명이면 위조로 보고 스트립(익명 강등).
    # MCP(/mcp)는 자체 신뢰경계(api-key+admin)라 예외. enforce off면 무회귀(검증 결과 미반영).
    if settings.twin_identity_enforce and not request.url.path.startswith("/mcp"):
        from .identity import identity_valid, strip_identity_headers
        if not identity_valid(request.headers, settings.twin_api_key):
            strip_identity_headers(request.scope)
            from starlette.datastructures import Headers
            request._headers = Headers(scope=request.scope)   # 스트립된 scope로 캐시 재생성
    token = set_actor(
        request.headers.get("x-twin-user"),
        request.headers.get("x-twin-role"),
        (request.client.host if request.client else None),
    )
    try:
        return await call_next(request)
    finally:
        reset_actor(token)


# 요청 계측(P0 — perf-ux-enhancement.plan §P0): 라우트 템플릿 단위 지연·HIS 호출수.
# 비PHI(환자 ID가 든 원시 경로는 키로 쓰지 않음) → /metrics 집계 + 내부 확인용 응답 헤더.
@app.middleware("http")
async def _telemetry_mw(request, call_next):
    import time as _time

    from . import telemetry
    t0 = _time.perf_counter()
    tok = telemetry.begin_request()
    try:
        response = await call_next(request)
    except Exception:
        telemetry.end_request(tok, route=getattr(request.scope.get("route"), "path", None) or "<unmatched>",
                              method=request.method, dur_ms=(_time.perf_counter() - t0) * 1000)
        raise
    dur_ms = (_time.perf_counter() - t0) * 1000
    route = getattr(request.scope.get("route"), "path", None) or "<unmatched>"
    his = telemetry.end_request(tok, route=route, method=request.method, dur_ms=dur_ms)
    response.headers["X-Twin-Duration-Ms"] = str(int(dur_ms))
    if his:
        response.headers["X-Twin-His-Calls"] = str(his)
    return response


# ── 전역 예외 핸들러 (표준 {error:{code,message,details}}) ──
@app.exception_handler(RequestValidationError)
async def _validation_handler(request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={"error": {"code": "VALIDATION_ERROR", "message": "요청 검증 실패",
                           "details": jsonable_encoder(exc.errors())}},
    )


@app.exception_handler(StarletteHTTPException)
async def _http_handler(request, exc: StarletteHTTPException):
    # 라우터가 이미 {error:...} 로 던진 경우 그대로 전달
    if isinstance(exc.detail, dict) and "error" in exc.detail:
        return JSONResponse(status_code=exc.status_code, content=exc.detail)
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": f"HTTP_{exc.status_code}", "message": str(exc.detail)}},
    )


@app.exception_handler(Exception)
async def _unhandled_handler(request, exc: Exception):
    logging.getLogger("twin").exception("unhandled error")
    return JSONResponse(
        status_code=500,
        content={"error": {"code": "INTERNAL", "message": "내부 오류"}},
    )


# 보호 라우트: 인증 필요
_auth = [Depends(require_api_key)]
app.include_router(health.router)  # /health (liveness)는 공개, /health/deps는 라우터 내부에서 보호
app.include_router(metrics.router)  # /metrics (Prometheus 스크레이프, 비PHI 집계)
app.include_router(cds.router)  # /cds-services (CDS Hooks — 자체 HMAC Bearer 인증)
app.include_router(imaging.mesh_public_router)  # /imaging/staged/{token} (HMAC 서명 토큰 인증 — AI 페치, API키 불요)
app.include_router(twins.router, dependencies=_auth)
app.include_router(simulations.router, dependencies=_auth)
app.include_router(kpi.router, dependencies=_auth)
app.include_router(patients.router, dependencies=_auth)
app.include_router(alerts.router, dependencies=_auth)
app.include_router(organ.router, dependencies=_auth)
app.include_router(imaging.router, dependencies=_auth)
app.include_router(knowledge.router, dependencies=_auth)
app.include_router(persona.router, dependencies=_auth)
app.include_router(synthea.router, dependencies=_auth)
app.include_router(audit.router, dependencies=_auth)  # 감사 대시보드 (라우터 내부 관리자 게이트)
app.include_router(stream.router, dependencies=_auth)  # X3 SSE 실시간 대시보드 (비PHI 집계)
app.include_router(alert_rules.router, dependencies=_auth)  # X4 알림 라우팅 관리 (라우터 내부 관리자 게이트)
app.include_router(briefing.router, dependencies=_auth)     # X5 운영 브리핑 (라우터 내부 역할 게이트)
app.include_router(scenarios.router, dependencies=_auth)    # X6 시나리오 라이브러리

# MCP-FHIR 질의 서버(mcp-fhir-server.plan) — 기존 읽기 표면을 MCP 도구로 노출.
# flag off 기본 → 미마운트(무회귀). 전송 api-key + PHI 도구 admin 게이트는 mcp_server 내부.
if settings.mcp_enabled:
    from .mcp_server import build_mcp_app
    app.mount("/mcp", build_mcp_app())
    if not settings.mcp_deidentify:
        # 정책 예외(관리자 결정): MCP 응답에 PHI 원문 전송. 외부 전송 비식별 원칙의 명시적 이탈이므로
        # startup에 경고 고정(감사·운영 검토용). 기본값은 True(비식별)이며, 이 경고가 뜬다는 것은
        # 누군가 MCP_DEIDENTIFY=false로 명시했다는 뜻.
        logging.getLogger("twin.audit").warning(
            "MCP_DEIDENTIFY=false — MCP 응답에 PHI 직접식별자 원문 전송(정책 예외). "
            "소비 에이전트가 원내 인증·비식별 불요 대상인지 확인 필요.")


@app.get("/")
def root() -> dict:
    return {"service": "medical-digital-twin", "version": __version__, "docs": "/docs"}


@app.get("/api/v1/me", dependencies=_auth)
def me(x_twin_user: str | None = Header(default=None), x_twin_role: str | None = Header(default=None)) -> dict:
    """현재 세션 신원(프록시가 세션→헤더 전달). RBAC 화면 차등용."""
    return {"data": {"uid": x_twin_user or "anonymous", "role": x_twin_role or "clinician"}, "meta": {}}
