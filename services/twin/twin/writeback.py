"""FHIR write-back (A4-3) — 트윈 검증 위험을 HIS FHIR RiskAssessment로 기록.

원칙(HIS 정책과 정합): AI-flag 필수(meta.tag machine-generated + extension twin-ai-generated) ·
동의 게이트(HIS가 write에 적용) · 온디맨드(자동 write 금지, 의료진 액션) · 양측 감사.
토큰: SMART client_credentials(트윈 client에 patient/RiskAssessment.write 스코프).
"""
from __future__ import annotations

import base64
import json
import logging
import time

import httpx

from .config import settings

log = logging.getLogger("twin")
audit = logging.getLogger("twin.audit")

_AI_SYSTEM = "https://twin.example.org"
_AI_EXT = "https://twin.example.org/StructureDefinition/twin-ai-generated"
_token_cache: dict = {"value": None, "exp": 0.0}


class WritebackError(RuntimeError):
    pass


def validator_available() -> bool:
    """FHIR 구조 검증기(SOUP-20)가 실제로 탑재돼 동작하는지.

    `_validate_fhir`은 ImportError를 soft-skip한다(배포 이슈가 임상 write를 막지 않도록).
    그 대가로 **검증기가 없으면 안전 게이트가 조용히 무력화**되므로 관측 가능해야 한다.
    → `/health/deps`가 이 값을 노출하고, 테스트가 CI/프로덕션 환경에서 이를 단언한다.
    """
    try:
        from fhir.resources.R4B.riskassessment import RiskAssessment  # noqa: F401
        return True
    except ImportError:
        return False


def _validate_fhir(resource: dict) -> None:
    """POST 전 FHIR R4B 구조 검증(fail-closed) — 누락 필수필드·타입 오류를 의료기록 쓰기 전 차단.
    코드값 value-set 바인딩까지는 강제하지 않음(구조·필수 필드 중심). SaMD 안전 방어(SOUP-20).
    검증기 미탑재(ImportError)는 soft-skip — 배포 이슈가 임상 write를 통째로 막지 않도록.
    ⚠️ soft-skip은 게이트를 무력화하므로 `validator_available()`로 관측한다(/health/deps)."""
    rt = resource.get("resourceType")
    try:
        if rt == "RiskAssessment":
            from fhir.resources.R4B.riskassessment import RiskAssessment as _Model
        elif rt == "DocumentReference":
            from fhir.resources.R4B.documentreference import DocumentReference as _Model
        else:
            raise WritebackError(f"FHIR 검증 미지원 resourceType: {rt}")
    except ImportError as e:  # noqa: BLE001 — 검증기 부재는 임상 write 차단 사유 아님
        log.warning("fhir.resources 미탑재 — FHIR 구조검증 생략: %s", e)
        return
    try:
        _Model.model_validate(resource)
    except Exception as e:  # noqa: BLE001 — pydantic ValidationError 등 전부 write 차단
        raise WritebackError(f"FHIR 리소스 검증 실패({rt}): {str(e)[:200]}") from e


class ConsentRequired(WritebackError):
    """HIS 동의 게이트 — 환자 트윈/AI 활용 동의 필요(403)."""


class SmartSessionRequired(WritebackError):
    """write는 의료진 per-user SMART 토큰 필요(IDOR 방지) — SMART launch 세션 부재/불일치."""


def _handle_403(r) -> None:
    """HIS write 403 처리 — **동의 거부와 인가 실패를 구분**(오분류 방지).

    이전엔 모든 403을 `ConsentRequired`로 단정 → 스코프 부족·토큰 폐기·ACL 거부가 "동의 필요"로
    둔갑하고 라우터가 200 `written:false`로 반환해 **인가 실패가 관측되지 않았다**. HIS 응답 본문에
    동의 신호가 있을 때만 ConsentRequired, 그 외 403은 `WritebackError`로 표면화(감사·에러 노출).
    """
    from .log_scrub import scrub
    body = (getattr(r, "text", "") or "")
    if "consent" in body.lower() or "동의" in body:
        raise ConsentRequired("환자 트윈/AI 활용 동의 후 가능")
    log.warning("HIS writeback 403(비동의 인가 실패): %s", scrub(body[:200]))
    raise WritebackError(f"HIS 인가 거부(403·동의 외): {scrub(body[:120])}")


def user_token(uid: str | None, patient_id: str) -> str:
    """의료진의 patient-scoped SMART 토큰(콜백이 Redis 저장). HIS가 patient 스코프 강제 → 타 환자 write 차단.
    토큰의 patient ≠ 대상 → 거부(IDOR). 부재/만료 → SMART 재진입 필요."""
    if not uid:
        raise SmartSessionRequired("의료진 신원 없음 — SMART 세션 필요")
    from .db import get_redis
    raw = get_redis().get(f"smart:tok:{uid}")
    if not raw:
        raise SmartSessionRequired("SMART 세션 토큰 없음 — 차트에서 다시 진입(write는 환자별 토큰 필요)")
    d = json.loads(raw)
    if float(d.get("exp", 0)) < time.time():
        raise SmartSessionRequired("SMART 토큰 만료 — 차트 재진입")
    if str(d.get("patient")) != str(patient_id):
        raise SmartSessionRequired("토큰-환자 컨텍스트 불일치 — 해당 환자로 진입 필요")  # IDOR 차단
    return d["access_token"]


def _get_token() -> str:
    """SMART client_credentials 토큰(캐시). patient/RiskAssessment.write 스코프."""
    if _token_cache["value"] and time.monotonic() < _token_cache["exp"]:
        return _token_cache["value"]
    if not settings.twin_smart_client_secret:
        raise WritebackError("SMART client_secret 미설정")
    basic = base64.b64encode(
        f"{settings.twin_smart_client_id}:{settings.twin_smart_client_secret}".encode()).decode()
    r = httpx.post(settings.his_oauth_token_url,
                   data={"grant_type": "client_credentials",
                         "scope": "patient/RiskAssessment.write patient/DocumentReference.write"},
                   headers={"Authorization": f"Basic {basic}",
                            "Content-Type": "application/x-www-form-urlencoded"}, timeout=10)
    if r.status_code not in (200, 201) or "access_token" not in r.json():   # HIS는 201 반환
        raise WritebackError(f"토큰 발급 실패 {r.status_code}")   # 응답본문 제외(토큰엔드포인트 정보 누출 방지)
    body = r.json()
    _token_cache["value"] = body["access_token"]
    _token_cache["exp"] = time.monotonic() + max(30, int(body.get("expires_in", 300)) - 30)
    return _token_cache["value"]


def build_risk_assessment(pid: str, base: dict, occurrence_iso: str) -> dict:
    """트윈 위험투영(base) → FHIR RiskAssessment(AI-flag 필수)."""
    methods, predictions = [], []
    _yr10 = {"high": {"value": 10, "unit": "a", "system": "http://unitsofmeasure.org", "code": "a"}}
    if base.get("kcvdAscvd10yrPct") is not None:   # 한국 현지화·검증(preferred) — EHR에 명시 기록
        methods.append({"system": f"{_AI_SYSTEM}/risk-model", "code": "K-CVD", "display": "Korean ASCVD Risk (K-CVD 2023)"})
        predictions.append({"outcome": {"text": "ASCVD 10-year (K-CVD, Korea-specific)"},
                            "probabilityDecimal": round(base["kcvdAscvd10yrPct"] / 100, 4),
                            "whenRange": _yr10})
    if base.get("preventAscvd10yrPct") is not None:  # AHA PREVENT(현대·검증)
        methods.append({"system": f"{_AI_SYSTEM}/risk-model", "code": "PREVENT", "display": "AHA PREVENT (2023)"})
        predictions.append({"outcome": {"text": "ASCVD 10-year (AHA PREVENT)"},
                            "probabilityDecimal": round(base["preventAscvd10yrPct"] / 100, 4),
                            "whenRange": _yr10})
    if base.get("ascvd10yrPct") is not None:
        methods.append({"system": f"{_AI_SYSTEM}/risk-model", "code": "ASCVD-PCE", "display": "ASCVD Pooled Cohort Equations"})
        predictions.append({"outcome": {"text": "ASCVD 10-year CHD/stroke"},
                            "probabilityDecimal": round(base["ascvd10yrPct"] / 100, 4),
                            "whenRange": _yr10})
    if base.get("ukpdsChd10yrPct") is not None:
        methods.append({"system": f"{_AI_SYSTEM}/risk-model", "code": "UKPDS56", "display": "UKPDS Risk Engine (CHD)"})
        predictions.append({"outcome": {"text": "UKPDS CHD 10-year (diabetes)"},
                            "probabilityDecimal": round(base["ukpdsChd10yrPct"] / 100, 4),
                            "whenRange": {"high": {"value": 10, "unit": "a", "system": "http://unitsofmeasure.org", "code": "a"}}})
    if base.get("egfr") is not None:
        methods.append({"system": f"{_AI_SYSTEM}/risk-model", "code": "CKD-EPI-2021", "display": "CKD-EPI 2021 eGFR"})
    note = base.get("disclaimer") or "디지털 트윈 자동 산출 — 참고용, 임상 판단 대체 아님."
    if base.get("egfr") is not None:
        note = f"eGFR {base.get('egfr')} ({base.get('ckdStage')}). 종합 위험지수 {base.get('riskIndex')}({base.get('riskLevel')}). " + note
    return {
        "resourceType": "RiskAssessment",
        "meta": {"tag": [{"system": _AI_SYSTEM, "code": "machine-generated", "display": "Digital Twin (AI)"}]},
        "extension": [{"url": _AI_EXT, "valueBoolean": True}],
        "status": "final",
        "subject": {"reference": f"Patient/{pid}"},
        "occurrenceDateTime": occurrence_iso,
        "method": {"coding": methods, "text": " · ".join(m["code"] for m in methods)},
        "prediction": predictions,
        "note": [{"text": note}],
    }


def write_risk_assessment(pid: str, base: dict, occurrence_iso: str, token: str) -> dict:
    """RiskAssessment를 HIS FHIR에 POST(온디맨드, 의료진 per-user 토큰). 반환: {id, status}."""
    resource = build_risk_assessment(pid, base, occurrence_iso)
    _validate_fhir(resource)   # POST 전 R4B 구조 검증(fail-closed)
    r = httpx.post(f"{settings.his_fhir_public_base.rstrip('/')}/RiskAssessment",
                   json=resource, headers={"Authorization": f"Bearer {token}",
                                           "Content-Type": "application/json"}, timeout=15)  # HIS는 fhir+json 미파싱
    if r.status_code == 403:
        _handle_403(r)
    if r.status_code not in (200, 201):
        raise WritebackError(f"write 실패 {r.status_code}: {r.text[:160]}")
    audit.info("PHI_WRITE resource=RiskAssessment/Patient/%s endpoint=writeback-risk", pid)
    out = r.json() if r.headers.get("content-type", "").startswith("application/fhir+json") or r.text.startswith("{") else {}
    return {"id": out.get("id"), "status": out.get("status", "final"),
            "predictions": len(resource["prediction"]), "methods": resource["method"]["text"]}


def build_document_reference(pid: str, sbar: dict, occurrence_iso: str) -> dict:
    """SBAR 인계 → FHIR DocumentReference(AI-flag 필수, 본문 base64)."""
    text = ("[SBAR 인계 — 디지털 트윈 자동생성]\n"
            f"S(상황): {sbar.get('S', '')}\nB(배경): {sbar.get('B', '')}\n"
            f"A(평가): {sbar.get('A', '')}\nR(권고): {sbar.get('R', '')}\n\n"
            "※ 참고용 자동 요약 · 임상 판단 대체 아님")
    data_b64 = base64.b64encode(text.encode()).decode()
    return {
        "resourceType": "DocumentReference",
        "meta": {"tag": [{"system": _AI_SYSTEM, "code": "machine-generated", "display": "Digital Twin (AI)"}]},
        "extension": [{"url": _AI_EXT, "valueBoolean": True}],
        "status": "current",
        "type": {"coding": [{"system": f"{_AI_SYSTEM}/doc-type", "code": "SBAR", "display": "SBAR Handoff"}],
                 "text": "SBAR 인계 요약"},
        "subject": {"reference": f"Patient/{pid}"},
        "date": occurrence_iso,
        "author": [{"display": "Medical Digital Twin"}],
        "content": [{"attachment": {"contentType": "text/plain; charset=utf-8",
                                    "data": data_b64, "title": "SBAR 인계 요약"}}],
    }


def write_document_reference(pid: str, sbar: dict, occurrence_iso: str, token: str) -> dict:
    """SBAR DocumentReference를 HIS FHIR에 POST(온디맨드, 의료진 per-user 토큰). 반환: {id, status}."""
    resource = build_document_reference(pid, sbar, occurrence_iso)
    _validate_fhir(resource)   # POST 전 R4B 구조 검증(fail-closed)
    r = httpx.post(f"{settings.his_fhir_public_base.rstrip('/')}/DocumentReference",
                   json=resource, headers={"Authorization": f"Bearer {token}",
                                           "Content-Type": "application/json"}, timeout=15)
    if r.status_code == 403:
        _handle_403(r)
    if r.status_code not in (200, 201):
        raise WritebackError(f"write 실패 {r.status_code}: {r.text[:160]}")
    audit.info("PHI_WRITE resource=DocumentReference/Patient/%s endpoint=writeback-sbar", pid)
    out = r.json() if r.text.startswith("{") else {}
    return {"id": out.get("id"), "status": out.get("status", "current"), "type": "SBAR"}


def build_soap_document(pid: str, soap: dict, occurrence_iso: str) -> dict:
    """경과기록 SOAP(임상의 검토·편집 초안) → FHIR DocumentReference. 트윈-assisted 플래그."""
    text = ("[경과기록 SOAP — 디지털 트윈 초안·임상의 검토·편집]\n"
            f"S(주관/상황): {soap.get('S', '')}\nO(객관): {soap.get('O', '')}\n"
            f"A(평가): {soap.get('A', '')}\nP(계획): {soap.get('P', '')}\n\n"
            "※ 트윈 자동 초안을 임상의가 검토·편집 · 진단 확정 아님")
    data_b64 = base64.b64encode(text.encode()).decode()
    return {
        "resourceType": "DocumentReference",
        "meta": {"tag": [{"system": _AI_SYSTEM, "code": "machine-generated", "display": "Digital Twin (assisted)"}]},
        "extension": [{"url": _AI_EXT, "valueBoolean": True}],
        "status": "current",
        "type": {"coding": [{"system": f"{_AI_SYSTEM}/doc-type", "code": "SOAP", "display": "SOAP Progress Note"}],
                 "text": "경과기록(SOAP)"},
        "subject": {"reference": f"Patient/{pid}"},
        "date": occurrence_iso,
        "author": [{"display": "Medical Digital Twin (assisted)"}],
        "content": [{"attachment": {"contentType": "text/plain; charset=utf-8",
                                    "data": data_b64, "title": "경과기록 SOAP"}}],
    }


def write_soap_note(pid: str, soap: dict, occurrence_iso: str, token: str) -> dict:
    """SOAP DocumentReference를 HIS FHIR에 POST(온디맨드, 의료진 per-user 토큰). 반환: {id, status}."""
    resource = build_soap_document(pid, soap, occurrence_iso)
    _validate_fhir(resource)   # POST 전 R4B 구조 검증(fail-closed)
    r = httpx.post(f"{settings.his_fhir_public_base.rstrip('/')}/DocumentReference",
                   json=resource, headers={"Authorization": f"Bearer {token}",
                                           "Content-Type": "application/json"}, timeout=15)
    if r.status_code == 403:
        _handle_403(r)
    if r.status_code not in (200, 201):
        raise WritebackError(f"write 실패 {r.status_code}: {r.text[:160]}")
    audit.info("PHI_WRITE resource=DocumentReference/Patient/%s endpoint=writeback-soap", pid)
    out = r.json() if r.text.startswith("{") else {}
    return {"id": out.get("id"), "status": out.get("status", "current"), "type": "SOAP"}
