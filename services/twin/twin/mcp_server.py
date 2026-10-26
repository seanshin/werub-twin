"""MCP-FHIR 질의 서버 (mcp-fhir-server.plan) — 기존 트윈 읽기 표면을 Model Context Protocol
도구로 노출한다. 외부 임상 LLM 에이전트가 표준 프로토콜로 트윈/HIS를 대화형 질의.

설계 원칙(플랜 §1.1·§3):
- 새 지능 아님 — 기존 서비스 함수를 직접 호출하는 표준 어댑터(HTTP 재진입·로직 복제 없음).
- 읽기 전용 — writeback/부작용 도구 0. PHI 트윈 저장 없음(온디맨드·미영속).
- 신뢰경계: 전송 계층 api-key(twin_api_key) 필수 → PHI 도구는 admin(X-Twin-Role) 추가 게이트.
  모든 도구 호출 감사(PHI_ACCESS ... endpoint=mcp:<tool>). flag off 기본 → 미마운트(무회귀).
"""
from __future__ import annotations

import logging
import re
import secrets
from typing import Any

from mcp.server.fastmcp import Context, FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from .config import settings
from .db import SessionLocal

# PHI 접근 감사 — routers.patients와 동일 로거("twin.audit"). DBAuditHandler가 이 로거에 부착되어
# PHI_ACCESS 라인을 audit_logs로 영속(install_db_audit_handler).
audit = logging.getLogger("twin.audit")

# 식별자 추정 숫자열(주민번호/MRN) 자유텍스트 입력 차단 — routers.patients H2 가드와 동일 패턴.
_PHI_ID_RE = re.compile(r"\d{6}\s*-\s*\d{7}|\d{7,}")

_INSTRUCTIONS = (
    "Medical Digital Twin 읽기 질의 도구. 위험투영·NEWS2 조기경보·환자개요·코호트 KPI·FHIR 조회, "
    "SBAR 인계·임상요약·검사 시계열·약물 DUR·대화형 질의·워크리스트 트리아지 제공. "
    "모두 읽기 전용·조언적(진단 아님·인간 최종판단). 환자 식별정보(주민번호/MRN 등)를 인자로 넣지 말 것."
)


def _new_mcp() -> FastMCP:
    m = FastMCP(
        "twin-mcp",
        instructions=_INSTRUCTIONS,
        stateless_http=True,
        json_response=True,
        streamable_http_path="/",   # /mcp 마운트 하위 루트 → 최종 엔드포인트 정확히 /mcp
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=settings.mcp_dns_rebinding_protection,
            allowed_hosts=[h.strip() for h in settings.mcp_allowed_hosts.split(",") if h.strip()],
        ),
    )
    _register_tools(m)
    return m


def _require_admin(ctx: Context) -> None:
    """PHI 도구 스코프 게이트 — 프록시가 세션→X-Twin-Role 헤더로 전달(routers.audit 규약)."""
    req = getattr(ctx.request_context, "request", None)
    role = (req.headers.get("x-twin-role") if req else None) or ""
    if role.lower() != "admin":
        raise ToolError("FORBIDDEN: 관리자(admin) 스코프 필요 — X-Twin-Role: admin")


def _guard_free_text(*vals: Any) -> None:
    for v in vals:
        if v and _PHI_ID_RE.search(str(v)):
            raise ToolError("PHI_SUSPECTED: 식별자 추정 숫자열은 입력 금지(비식별 질의만)")


def _actor_uid(ctx: Context) -> str | None:
    """호출 의료진 uid(X-Twin-User) — writeback per-user SMART 토큰 조회용."""
    req = getattr(ctx.request_context, "request", None)
    return (req.headers.get("x-twin-user") if req else None) or None


# 직접 식별자 키(소문자 비교) — FHIR R4 표준 식별필드 + 트윈 개요 인적정보 키.
# name=HumanName/데모그래픽 이름, identifier=주민번호/MRN, address/telecom/photo/contact/
# birthDate=Patient 식별필드, mrn=개요 최상위. (evidence는 title·drug_check는 medications 키라
# 비-PHI가 name 키를 쓰지 않음 → 과잉마스킹 없음.)
_DEID_KEYS = frozenset({
    "name", "mrn", "identifier", "address", "telecom", "photo", "contact", "birthdate",
})


def _deid(obj: Any) -> Any:
    """MCP 응답에서 **직접 식별자 필드**를 재귀 마스킹(mcp_deidentify=True 시).
    키는 보존하고 값만 '[비식별]'로 치환 → 소비 에이전트가 '필드 존재'는 알되 식별정보는 못 봄.
    ※ 완전한 비식별(HIPAA Safe Harbor 18종·자유텍스트 내 이름 등)이 아니라 **명백한 직접
      식별자 필드**만 제거한다. SBAR 등 자유서술은 애초에 환자명 미포함 설계."""
    if isinstance(obj, dict):
        return {k: ("[비식별]" if k.lower() in _DEID_KEYS else _deid(v)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_deid(x) for x in obj]
    return obj


def _tag(payload: dict) -> dict:
    """기존 {data,meta} 응답에 MCP 경유 표식 추가 + 정책상 직접식별자 비식별.
    mcp_deidentify(기본 True·안전)면 data 내 PHI 필드 마스킹. 끄면(admin 정책결정) 원문 반환하되
    meta.deidentified=False로 명시 → 감사에서 'PHI 원문 전송' 사례를 응답 수준에서 식별 가능."""
    if isinstance(payload, dict):
        deid = settings.mcp_deidentify
        if deid:
            payload = _deid(payload)
        meta = dict(payload.get("meta") or {})
        meta["via"] = "mcp"
        meta["deidentified"] = deid
        payload = {**payload, "meta": meta}
    return payload


def _register_tools(m: FastMCP) -> None:
    @m.tool(structured_output=False,
            description="환자 합병증 위험 투영(eGFR+종합지수)+생활습관 What-if. PHI·admin. 읽기 전용.")
    def twin_risk_projection(patient_id: str, ctx: Context,
                             hba1c: float | None = None, sbp: float | None = None,
                             ldl: float | None = None, smoker: bool | None = None) -> dict:
        _require_admin(ctx)
        audit.info("PHI_ACCESS resource=Patient/%s endpoint=mcp:twin_risk_projection", patient_id)
        from .routers.patients import risk_projection
        return _tag(risk_projection(patient_id, hba1c=hba1c, sbp=sbp, ldl=ldl, smoker=smoker))

    @m.tool(structured_output=False,
            description="NEWS2 임상 악화 조기경보 — 활력에서 산출. PHI·admin. 읽기 전용.")
    def twin_early_warning(patient_id: str, ctx: Context) -> dict:
        _require_admin(ctx)
        audit.info("PHI_ACCESS resource=Patient/%s endpoint=mcp:twin_early_warning", patient_id)
        from .routers.patients import early_warning
        return _tag(early_warning(patient_id))

    @m.tool(structured_output=False,
            description="Patient-360 개요 — 병상·트윈·임상·위험·영상 집계. PHI·admin. 읽기 전용.")
    def twin_patient_overview(patient_id: str, ctx: Context) -> dict:
        _require_admin(ctx)
        audit.info("PHI_ACCESS resource=Patient/%s endpoint=mcp:twin_patient_overview", patient_id)
        from .routers.patients import patient_overview
        db = SessionLocal()
        try:
            return _tag(patient_overview(patient_id, db))
        finally:
            db.close()

    @m.tool(structured_output=False,
            description="병동 계층 코호트 KPI(위험분포·악화·임상부담). 비PHI 집계. api-key. 읽기 전용.")
    def twin_cohort_kpi(ctx: Context) -> dict:
        # 비PHI 파생지표만 — admin 불요(전송 api-key로 충분). MCP 표면은 전건 접근추적 →
        # DBAuditHandler가 영속하도록 PHI_ACCESS 형식 사용(resource로 비PHI 집계임을 명시).
        audit.info("PHI_ACCESS resource=Cohort(non-PHI-aggregate) endpoint=mcp:twin_cohort_kpi")
        from .routers.kpi import cohort_kpi
        db = SessionLocal()
        try:
            return _tag(cohort_kpi(db))
        finally:
            db.close()

    @m.tool(structured_output=False,
            description="HIS FHIR R4 단일 리소스 조회. PHI·admin·일시(미저장). 읽기 전용.")
    def fhir_read(resource: str, resource_id: str, ctx: Context) -> dict:
        _require_admin(ctx)
        _guard_free_text(resource)  # resource_id는 정당한 식별자 → 미가드
        audit.info("PHI_ACCESS resource=%s/%s endpoint=mcp:fhir_read",
                   resource, resource_id)
        from .clients.his import HISClient
        return _tag({"data": HISClient().fhir_read(resource, resource_id),
                     "meta": {"source": "HIS FHIR R4", "stored": False}})

    @m.tool(structured_output=False,
            description="HIS FHIR R4 검색(Bundle 반환). PHI·admin·일시(미저장). 읽기 전용. "
                        "params는 FHIR 검색 파라미터 dict(자유텍스트 식별자 금지).")
    def fhir_search(resource: str, ctx: Context, params: dict[str, Any] | None = None) -> dict:
        _require_admin(ctx)
        params = params or {}
        _guard_free_text(resource, *[str(v) for v in params.values()])
        audit.info("PHI_ACCESS resource=%s endpoint=mcp:fhir_search", resource)
        from .clients.his import HISClient
        return _tag({"data": HISClient().fhir_search(resource, **params),
                     "meta": {"source": "HIS FHIR R4", "stored": False}})

    # ── v2 읽기 도구 확장 (읽기 전용·PHI admin·전건 감사) ──
    @m.tool(structured_output=False,
            description="SBAR 인계 요약(트윈+FHIR 결정론적·AI 비의존). PHI·admin·미저장. 읽기 전용.")
    def twin_handoff(patient_id: str, ctx: Context, evidence: bool = False) -> dict:
        _require_admin(ctx)
        audit.info("PHI_ACCESS resource=Patient/%s endpoint=mcp:twin_handoff", patient_id)
        from .routers.patients import patient_handoff
        db = SessionLocal()
        try:
            return _tag(patient_handoff(patient_id, db, evidence))
        finally:
            db.close()

    @m.tool(structured_output=False,
            description="HIS FHIR 온디맨드 임상 요약(진단·약물·알레르기). PHI·admin·미저장. 읽기 전용.")
    def twin_clinical(patient_id: str, ctx: Context) -> dict:
        _require_admin(ctx)
        audit.info("PHI_ACCESS resource=Patient/%s endpoint=mcp:twin_clinical", patient_id)
        from .routers.patients import patient_clinical
        return _tag(patient_clinical(patient_id))

    @m.tool(structured_output=False,
            description="검사 시계열(분석물질별 일자·eGFR 파생). PHI·admin·미저장. 읽기 전용.")
    def twin_labs(patient_id: str, ctx: Context) -> dict:
        _require_admin(ctx)
        audit.info("PHI_ACCESS resource=Patient/%s endpoint=mcp:twin_labs", patient_id)
        from .routers.patients import patient_labs_series
        return _tag(patient_labs_series(patient_id))

    @m.tool(structured_output=False,
            description="약물 상호작용 + DUR 정본 점검(식약처 7유형). PHI·admin·미저장. 읽기 전용.")
    def twin_drug_check(patient_id: str, ctx: Context, dur: bool = True, adr: bool = False) -> dict:
        _require_admin(ctx)
        audit.info("PHI_ACCESS resource=Patient/%s endpoint=mcp:twin_drug_check", patient_id)
        from .routers.patients import drug_check
        return _tag(drug_check(patient_id, dur=dur, adr=adr))

    @m.tool(structured_output=False,
            description="비식별 환자 컨텍스트 대화형 질의(트윈 AI 답변). PHI·admin·미저장. "
                        "질문에 환자 식별자(주민번호/MRN 등) 금지. 읽기 전용.")
    def twin_narrative_ask(patient_id: str, question: str, ctx: Context, evidence: bool = False) -> dict:
        _require_admin(ctx)
        _guard_free_text(question)
        audit.info("PHI_ACCESS resource=Patient/%s endpoint=mcp:twin_narrative_ask", patient_id)
        from .routers.patients import _NarrativeAsk, patient_narrative_ask
        db = SessionLocal()
        try:
            return _tag(patient_narrative_ask(patient_id, _NarrativeAsk(question=question), db, evidence))
        finally:
            db.close()

    @m.tool(structured_output=False,
            description="환자 워크리스트 — (활성 고위험 알림 × 위험) 정렬 트리아지. PHI·admin. 읽기 전용.")
    def twin_worklist(ctx: Context) -> dict:
        _require_admin(ctx)
        audit.info("PHI_ACCESS resource=Worklist endpoint=mcp:twin_worklist")
        from .routers.patients import worklist
        db = SessionLocal()
        try:
            # admin 컨텍스트(MCP가 이미 검증) — clinician 필터 미지정 → 전체 코호트(admin 뷰).
            return _tag(worklist(db, clinician=None, with_clinician=False,
                                 x_twin_user=None, x_twin_role="admin"))
        finally:
            db.close()

    # ── v3 쓰기(writeback) 도구 — mcp_writeback_enabled on일 때만 등록(기본 off → 읽기 전용 유지) ──
    # 4중 게이트: ①플래그 등록 ②admin ③confirm=true 명시(미확인=프리뷰·미기록) ④per-user SMART 세션
    # (user_token — 활성 세션 없으면 403). + 동의 게이트·IDOR·AI-flag·감사(writeback 함수 내재).
    if settings.mcp_writeback_enabled:
        _register_writeback_tools(m)


def _register_writeback_tools(m: FastMCP) -> None:
    @m.tool(structured_output=False,
            description="트윈 검증 위험을 HIS FHIR RiskAssessment로 기록. PHI·admin·per-user SMART 세션 필수. "
                        "confirm=false(기본)=프리뷰만·미기록; confirm=true라야 실제 write(인간 확인 루프).")
    def twin_writeback_risk(patient_id: str, ctx: Context, confirm: bool = False) -> dict:
        _require_admin(ctx)
        if not confirm:
            from .routers.patients import risk_projection
            return _tag({"data": {"written": False, "preview": risk_projection(patient_id)["data"]},
                         "meta": {"confirmRequired": True, "willWrite": "FHIR RiskAssessment",
                                  "note": "confirm=true + 활성 SMART 세션(per-user)라야 실제 기록"}})
        audit.info("PHI_ACCESS resource=Patient/%s endpoint=mcp:twin_writeback_risk", patient_id)
        from .routers.patients import writeback_risk
        return _tag(writeback_risk(patient_id, x_twin_user=_actor_uid(ctx)))

    @m.tool(structured_output=False,
            description="SBAR 인계를 HIS FHIR DocumentReference로 기록. PHI·admin·per-user SMART 세션 필수. "
                        "confirm=false(기본)=프리뷰만·미기록; confirm=true라야 실제 write.")
    def twin_writeback_sbar(patient_id: str, ctx: Context, confirm: bool = False) -> dict:
        _require_admin(ctx)
        db = SessionLocal()
        try:
            if not confirm:
                from .routers.patients import patient_handoff
                sbar = patient_handoff(patient_id, db)["data"]["sbar"]
                return _tag({"data": {"written": False, "preview": sbar},
                             "meta": {"confirmRequired": True, "willWrite": "FHIR DocumentReference(SBAR)",
                                      "note": "confirm=true + 활성 SMART 세션이라야 실제 기록"}})
            audit.info("PHI_ACCESS resource=Patient/%s endpoint=mcp:twin_writeback_sbar", patient_id)
            from .routers.patients import writeback_sbar
            return _tag(writeback_sbar(patient_id, db, x_twin_user=_actor_uid(ctx)))
        finally:
            db.close()

    @m.tool(structured_output=False,
            description="경과기록 SOAP를 HIS FHIR DocumentReference로 기록. PHI·admin·per-user SMART 세션 필수. "
                        "confirm=false(기본)=프리뷰만·미기록; confirm=true라야 실제 write.")
    def twin_writeback_soap(patient_id: str, ctx: Context,
                            s: str = "", o: str = "", a: str = "", p: str = "",
                            confirm: bool = False) -> dict:
        _require_admin(ctx)
        _guard_free_text(s, o, a, p)
        soap = {"S": s, "O": o, "A": a, "P": p}
        if not any(soap.values()):
            raise ToolError("EMPTY_SOAP: S/O/A/P 중 하나 이상 필요")
        if not confirm:
            return _tag({"data": {"written": False, "preview": soap},
                         "meta": {"confirmRequired": True, "willWrite": "FHIR DocumentReference(SOAP)",
                                  "note": "confirm=true + 활성 SMART 세션이라야 실제 기록"}})
        audit.info("PHI_ACCESS resource=Patient/%s endpoint=mcp:twin_writeback_soap", patient_id)
        from .routers.patients import _SoapIn, writeback_soap
        return _tag(writeback_soap(patient_id, _SoapIn(S=s, O=o, A=a, P=p), x_twin_user=_actor_uid(ctx)))


class _ApiKeyMiddleware(BaseHTTPMiddleware):
    """전송 계층 api-key 게이트 — /mcp 마운트 전체(도구 목록 포함) fail-closed.

    twin_api_key 재사용(security.require_api_key와 동일 규칙): 미설정→503, 무효→401.
    admin 스코프는 PHI 도구별로 추가 검증(_require_admin).
    """

    async def dispatch(self, request, call_next):
        key = settings.twin_api_key
        if not key:
            return JSONResponse(
                status_code=503,
                content={"error": {"code": "API_KEY_NOT_CONFIGURED", "message": "TWIN_API_KEY 미설정"}},
            )
        provided: str | None = None
        authz = request.headers.get("authorization")
        if authz and authz.lower().startswith("bearer "):
            provided = authz[7:].strip()
        elif request.headers.get("x-api-key"):
            provided = request.headers["x-api-key"].strip()
        if not provided or not secrets.compare_digest(provided, key):
            return JSONResponse(
                status_code=401,
                content={"error": {"code": "UNAUTHENTICATED", "message": "API 키가 없거나 유효하지 않음"}},
            )
        return await call_next(request)


# 모듈 로드 시 1회 구성(도구/보안 설정 확정). 마운트는 main.py가 flag on일 때만.
mcp = _new_mcp()


def build_mcp_app():
    """마운트할 ASGI 앱(streamable-HTTP) + 전송 api-key 미들웨어."""
    app = mcp.streamable_http_app()
    app.add_middleware(_ApiKeyMiddleware)
    return app
