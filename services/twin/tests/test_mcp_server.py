"""MCP-FHIR 질의 서버 신뢰경계·어댑터 검증 (mcp-fhir-server.plan §4).

핵심 = 신뢰경계(전송 api-key·PHI 도구 admin·PHI 가드·읽기 전용)와 기존 서비스 함수로의
얇은 위임(_tag via=mcp). 서비스 함수 자체 로직은 각 엔드포인트 테스트가 이미 커버 → 여기선
어댑터 계층만. flag off 기본 시 미마운트(무회귀)도 확인한다.
"""
from __future__ import annotations

import json

import pytest
from starlette.testclient import TestClient

from twin.config import settings
from twin.mcp_server import build_mcp_app

_H = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
_KEY = {"X-API-Key": "test-key"}
_ADMIN = {"X-API-Key": "test-key", "X-Twin-Role": "admin"}


@pytest.fixture(scope="module")
def mcp_client():
    # build_mcp_app: streamable_http_path="/" → 엔드포인트는 "/". base_url=localhost(allowed_hosts).
    # module 스코프: FastMCP 싱글턴 session_manager는 인스턴스당 .run() 1회만 허용 → 모듈 내 1회 구동.
    app = build_mcp_app()
    with TestClient(app, base_url="http://localhost") as c:
        yield c


def _rpc(c, method, params=None, headers=None):
    body = {"jsonrpc": "2.0", "id": 1, "method": method}
    if params is not None:
        body["params"] = params
    r = c.post("/", json=body, headers={**_H, **(headers or {})})
    return r


def _result(r):
    try:
        d = r.json()
    except Exception:  # SSE 프레이밍 폴백
        line = [ln for ln in r.text.splitlines() if ln.startswith("data:")]
        d = json.loads(line[-1][5:]) if line else {}
    return d.get("result", {})


def _call(c, tool, args, headers):
    r = _rpc(c, "tools/call", {"name": tool, "arguments": args}, headers)
    return _result(r)


def _text(res):
    return (res.get("content") or [{}])[0].get("text", "")


# ── 전송 계층 api-key 게이트 ──

def test_transport_requires_api_key(mcp_client):
    r = _rpc(mcp_client, "tools/list", headers={})  # 키 없음
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "UNAUTHENTICATED"


def test_transport_rejects_bad_key(mcp_client):
    r = _rpc(mcp_client, "tools/list", headers={"X-API-Key": "wrong"})
    assert r.status_code == 401


def test_api_key_not_configured_returns_503(mcp_client, monkeypatch):
    monkeypatch.setattr(settings, "twin_api_key", "")
    r = _rpc(mcp_client, "tools/list", headers=_KEY)
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "API_KEY_NOT_CONFIGURED"


def test_bearer_token_accepted(mcp_client):
    r = _rpc(mcp_client, "tools/list", headers={"Authorization": "Bearer test-key"})
    assert r.status_code == 200


# ── 도구 노출 = 읽기 전용 6종, writeback 없음 ──

def test_tools_list_exposes_readonly_tools(mcp_client):
    res = _result(_rpc(mcp_client, "tools/list", headers=_KEY))
    names = {t["name"] for t in res.get("tools", [])}
    assert names == {
        # v1
        "twin_risk_projection", "twin_early_warning", "twin_patient_overview",
        "twin_cohort_kpi", "fhir_read", "fhir_search",
        # v2 읽기 확장
        "twin_handoff", "twin_clinical", "twin_labs", "twin_drug_check",
        "twin_narrative_ask", "twin_worklist",
    }
    # 부작용/writeback 도구가 새지 않았는지(읽기 전용 불변식)
    assert not any("writeback" in n or "write" in n or "delete" in n for n in names)


# ── PHI 도구 admin 스코프 게이트 ──

@pytest.mark.parametrize("tool,args", [
    ("twin_risk_projection", {"patient_id": "p1"}),
    ("twin_early_warning", {"patient_id": "p1"}),
    ("twin_patient_overview", {"patient_id": "p1"}),
    ("fhir_read", {"resource": "Patient", "resource_id": "p1"}),
    ("fhir_search", {"resource": "Patient"}),
    # v2
    ("twin_handoff", {"patient_id": "p1"}),
    ("twin_clinical", {"patient_id": "p1"}),
    ("twin_labs", {"patient_id": "p1"}),
    ("twin_drug_check", {"patient_id": "p1"}),
    ("twin_narrative_ask", {"patient_id": "p1", "question": "요약해줘"}),
    ("twin_worklist", {}),
])
def test_phi_tools_require_admin(mcp_client, tool, args):
    res = _call(mcp_client, tool, args, _KEY)  # api-key만, admin 아님
    assert res.get("isError") is True
    assert "FORBIDDEN" in _text(res)


# ── PHI 입력 가드(식별자 추정 숫자열 차단) ──

def test_phi_guard_blocks_identifier_in_search(mcp_client):
    res = _call(mcp_client, "fhir_search",
                {"resource": "Patient", "params": {"identifier": "1234567"}}, _ADMIN)
    assert res.get("isError") is True
    assert "PHI_SUSPECTED" in _text(res)


# ── 얇은 위임 + {data,meta} via=mcp 표식 ──

def test_delegates_to_service_and_tags_via_mcp(mcp_client, monkeypatch):
    import twin.routers.patients as P
    monkeypatch.setattr(P, "risk_projection",
                        lambda pid, **kw: {"data": {"pid": pid, "ascvd": 9.9}, "meta": {"source": "svc"}})
    res = _call(mcp_client, "twin_risk_projection", {"patient_id": "px"}, _ADMIN)
    assert res.get("isError") is False
    payload = json.loads(_text(res))
    assert payload["data"] == {"pid": "px", "ascvd": 9.9}
    assert payload["meta"]["via"] == "mcp"          # MCP 경유 표식
    assert payload["meta"]["source"] == "svc"        # 원 meta 보존


def test_whatif_params_forwarded(mcp_client, monkeypatch):
    seen = {}
    import twin.routers.patients as P

    def _fake(pid, **kw):
        seen.update(kw)
        return {"data": {}, "meta": {}}
    monkeypatch.setattr(P, "risk_projection", _fake)
    _call(mcp_client, "twin_risk_projection",
          {"patient_id": "px", "hba1c": 8.1, "smoker": True}, _ADMIN)
    assert seen == {"hba1c": 8.1, "sbp": None, "ldl": None, "smoker": True}


# ── v2 확장 도구 ──

def test_v2_handoff_delegates_and_tags(mcp_client, monkeypatch):
    import twin.routers.patients as P
    monkeypatch.setattr(P, "patient_handoff",
                        lambda pid, db, ev: {"data": {"sbar": f"S:{pid}"}, "meta": {}})
    res = _call(mcp_client, "twin_handoff", {"patient_id": "pz"}, _ADMIN)
    assert res.get("isError") is False
    payload = json.loads(_text(res))
    assert payload["data"]["sbar"] == "S:pz"
    assert payload["meta"]["via"] == "mcp"


def test_v2_narrative_ask_guards_phi_in_question(mcp_client):
    res = _call(mcp_client, "twin_narrative_ask",
                {"patient_id": "p1", "question": "환자 1234567 상태는?"}, _ADMIN)
    assert res.get("isError") is True
    assert "PHI_SUSPECTED" in _text(res)


# ── v3 writeback(쓰기) — mcp_writeback_enabled 게이트 + confirm 인간 확인 루프 ──

def test_writeback_tools_absent_when_flag_off(mcp_client):
    """기본(flag off): 쓰기 도구 미등록 → 읽기 전용 표면 유지."""
    res = _result(_rpc(mcp_client, "tools/list", headers=_KEY))
    names = {t["name"] for t in res.get("tools", [])}
    assert not any(n.startswith("twin_writeback") for n in names)


@pytest.fixture(scope="module")
def wb_client():
    """writeback 활성 인스턴스(별도 빌드) — settings.mcp_writeback_enabled=True로 재구성."""
    from twin import mcp_server
    orig = settings.mcp_writeback_enabled
    settings.mcp_writeback_enabled = True
    try:
        m = mcp_server._new_mcp()   # 쓰기 도구 포함 신규 인스턴스(자체 session_manager)
        app = m.streamable_http_app()
        app.add_middleware(mcp_server._ApiKeyMiddleware)
        with TestClient(app, base_url="http://localhost") as c:
            yield c
    finally:
        settings.mcp_writeback_enabled = orig


def test_writeback_registered_when_enabled(wb_client):
    res = _result(_rpc(wb_client, "tools/list", headers=_KEY))
    names = {t["name"] for t in res.get("tools", [])}
    assert {"twin_writeback_risk", "twin_writeback_sbar", "twin_writeback_soap"} <= names


def test_writeback_requires_admin(wb_client):
    res = _call(wb_client, "twin_writeback_risk", {"patient_id": "p1"}, _KEY)  # admin 아님
    assert res.get("isError") is True
    assert "FORBIDDEN" in _text(res)


def test_writeback_preview_without_confirm_does_not_write(wb_client, monkeypatch):
    """confirm=false → 프리뷰만·미기록. 실제 write 함수 미호출 보장."""
    import twin.routers.patients as P
    monkeypatch.setattr(P, "risk_projection",
                        lambda pid, **kw: {"data": {"ascvd": 7.7}, "meta": {}})
    called = {"write": False}
    monkeypatch.setattr(P, "writeback_risk",
                        lambda *a, **k: called.__setitem__("write", True) or {"data": {}, "meta": {}})
    res = _call(wb_client, "twin_writeback_risk", {"patient_id": "px"}, _ADMIN)  # confirm 생략=false
    payload = json.loads(_text(res))
    assert payload["data"]["written"] is False
    assert payload["data"]["preview"] == {"ascvd": 7.7}
    assert payload["meta"]["confirmRequired"] is True
    assert called["write"] is False          # 실제 write 미호출(인간 확인 전)


def test_writeback_confirm_true_performs_write(wb_client, monkeypatch):
    import twin.routers.patients as P
    monkeypatch.setattr(P, "writeback_risk",
                        lambda pid, x_twin_user=None: {"data": {"written": True, "id": "RA-1"}, "meta": {}})
    res = _call(wb_client, "twin_writeback_risk", {"patient_id": "px", "confirm": True}, _ADMIN)
    payload = json.loads(_text(res))
    assert payload["data"]["written"] is True
    assert payload["meta"]["via"] == "mcp"


def test_writeback_soap_guards_phi(wb_client):
    res = _call(wb_client, "twin_writeback_soap",
                {"patient_id": "p1", "s": "환자 1234567 주소증", "confirm": True}, _ADMIN)
    assert res.get("isError") is True
    assert "PHI_SUSPECTED" in _text(res)


# ── 성공 위임 경로 커버리지 (각 도구가 서비스 함수로 위임 + via=mcp) ──

@pytest.mark.parametrize("tool,fn", [
    ("twin_early_warning", "early_warning"),
    ("twin_patient_overview", "patient_overview"),
    ("twin_clinical", "patient_clinical"),
    ("twin_labs", "patient_labs_series"),
    ("twin_drug_check", "drug_check"),
])
def test_read_tools_delegate_success(mcp_client, monkeypatch, tool, fn):
    import twin.routers.patients as P
    monkeypatch.setattr(P, fn, lambda *a, **k: {"data": {"ok": fn}, "meta": {}})
    res = _call(mcp_client, tool, {"patient_id": "px"}, _ADMIN)
    assert res.get("isError") is False
    payload = json.loads(_text(res))
    assert payload["data"] == {"ok": fn}
    assert payload["meta"]["via"] == "mcp"


def test_fhir_read_delegates(mcp_client, monkeypatch):
    from twin.clients import his as H
    monkeypatch.setattr(H.HISClient, "fhir_read", lambda self, r, i: {"resourceType": r, "id": i})
    res = _call(mcp_client, "fhir_read", {"resource": "Patient", "resource_id": "px"}, _ADMIN)
    payload = json.loads(_text(res))
    assert payload["data"]["id"] == "px"
    assert payload["meta"]["via"] == "mcp"
    assert payload["meta"]["stored"] is False


def test_fhir_search_delegates(mcp_client, monkeypatch):
    from twin.clients import his as H
    monkeypatch.setattr(H.HISClient, "fhir_search", lambda self, r, **p: {"resourceType": "Bundle", "res": r})
    res = _call(mcp_client, "fhir_search", {"resource": "Observation", "params": {"code": "abc"}}, _ADMIN)
    payload = json.loads(_text(res))
    assert payload["data"]["res"] == "Observation"
    assert payload["meta"]["via"] == "mcp"


def test_narrative_ask_delegates(mcp_client, monkeypatch):
    import twin.routers.patients as P
    monkeypatch.setattr(P, "patient_narrative_ask",
                        lambda pid, q, db, ev: {"data": {"answer": f"a:{q.question}"}, "meta": {}})
    res = _call(mcp_client, "twin_narrative_ask",
                {"patient_id": "px", "question": "상태 요약"}, _ADMIN)
    payload = json.loads(_text(res))
    assert payload["data"]["answer"] == "a:상태 요약"
    assert payload["meta"]["via"] == "mcp"


@pytest.mark.parametrize("tool,fn,args", [
    ("twin_writeback_sbar", "writeback_sbar", {}),
    ("twin_writeback_soap", "writeback_soap", {"s": "주소증", "a": "평가"}),
])
def test_writeback_confirm_true_delegates(wb_client, monkeypatch, tool, fn, args):
    import twin.routers.patients as P
    monkeypatch.setattr(P, fn, lambda *a, **k: {"data": {"written": True, "via_fn": fn}, "meta": {}})
    res = _call(wb_client, tool, {"patient_id": "px", "confirm": True, **args}, _ADMIN)
    assert res.get("isError") is False
    payload = json.loads(_text(res))
    assert payload["data"]["written"] is True
    assert payload["meta"]["via"] == "mcp"


def test_writeback_sbar_preview_without_confirm(wb_client, monkeypatch):
    import twin.routers.patients as P
    monkeypatch.setattr(P, "patient_handoff",
                        lambda pid, db: {"data": {"sbar": f"SBAR:{pid}"}, "meta": {}})
    res = _call(wb_client, "twin_writeback_sbar", {"patient_id": "pz"}, _ADMIN)
    payload = json.loads(_text(res))
    assert payload["data"]["written"] is False
    assert payload["data"]["preview"] == "SBAR:pz"


def test_worklist_delegates_success(mcp_client, monkeypatch):
    import twin.routers.patients as P
    monkeypatch.setattr(P, "worklist", lambda *a, **k: {"data": {"items": [1, 2, 3]}, "meta": {}})
    res = _call(mcp_client, "twin_worklist", {}, _ADMIN)
    assert res.get("isError") is False
    payload = json.loads(_text(res))
    assert payload["data"]["items"] == [1, 2, 3]
    assert payload["meta"]["via"] == "mcp"


def test_writeback_soap_empty_rejected(wb_client):
    res = _call(wb_client, "twin_writeback_soap", {"patient_id": "p1", "confirm": True}, _ADMIN)
    assert res.get("isError") is True
    assert "EMPTY_SOAP" in _text(res)


def test_writeback_soap_preview_without_confirm(wb_client):
    res = _call(wb_client, "twin_writeback_soap",
                {"patient_id": "p1", "s": "주소증 두통", "p": "경과관찰"}, _ADMIN)
    payload = json.loads(_text(res))
    assert payload["data"]["written"] is False
    assert payload["data"]["preview"] == {"S": "주소증 두통", "O": "", "A": "", "P": "경과관찰"}


# ── 코호트는 비PHI 집계 → api-key만으로 통과(admin 불요) ──

def test_cohort_is_api_key_only(mcp_client, monkeypatch):
    import twin.routers.kpi as K
    monkeypatch.setattr(K, "cohort_kpi", lambda db: {"data": {"wards": 2}, "meta": {}})
    res = _call(mcp_client, "twin_cohort_kpi", {}, _KEY)   # admin 헤더 없음
    assert res.get("isError") is False
    assert json.loads(_text(res))["data"] == {"wards": 2}


def test_cohort_call_is_audited(mcp_client, monkeypatch, caplog):
    """전건 감사 — 코호트(비PHI)도 DBAuditHandler가 영속하는 PHI_ACCESS 형식으로 남는다."""
    import logging

    import twin.routers.kpi as K
    from twin.audit import parse_phi_access
    monkeypatch.setattr(K, "cohort_kpi", lambda db: {"data": {}, "meta": {}})
    with caplog.at_level(logging.INFO, logger="twin.audit"):
        _call(mcp_client, "twin_cohort_kpi", {}, _KEY)
    lines = [r.getMessage() for r in caplog.records if r.name == "twin.audit"]
    # parse_phi_access가 인식(=DBAuditHandler 영속 대상)하고 mcp 엔드포인트 표기
    assert any(parse_phi_access(m) and "endpoint=mcp:twin_cohort_kpi" in m for m in lines)


# ── 무회귀: flag off 기본 → 메인 앱에 /mcp 미마운트 ──

def test_default_app_does_not_mount_mcp(client):
    assert settings.mcp_enabled is False
    r = client.post("/mcp/", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                    headers={"X-API-Key": "test-key"})
    assert r.status_code == 404


# ── 정책(관리 기능): MCP 응답 직접식별자 비식별 ──

def test_deid_masks_direct_identifiers_recursively():
    """_deid는 FHIR/개요 직접식별자 필드를 재귀 마스킹하되 임상 필드는 보존."""
    from twin.mcp_server import _deid
    src = {
        "resourceType": "Patient", "id": "px",
        "name": [{"family": "홍", "given": ["길동"]}],
        "identifier": [{"system": "MRN", "value": "12345"}],
        "birthDate": "1970-01-01", "address": [{"city": "서울"}],
        "telecom": [{"value": "010-0000-0000"}], "gender": "male",
        "extension": {"mrn": "M-9", "riskIndex": 42},
    }
    out = _deid(src)
    assert out["name"] == "[비식별]" and out["identifier"] == "[비식별]"
    assert out["birthDate"] == "[비식별]" and out["address"] == "[비식별]"
    assert out["telecom"] == "[비식별]"
    assert out["extension"]["mrn"] == "[비식별]"      # 중첩도 마스킹
    # 임상·구조 필드는 보존
    assert out["resourceType"] == "Patient" and out["id"] == "px"
    assert out["gender"] == "male" and out["extension"]["riskIndex"] == 42


def test_deid_default_on_masks_phi_in_fhir_read(mcp_client, monkeypatch):
    """기본(mcp_deidentify=True)에서 fhir_read PHI 원문이 마스킹되고 meta.deidentified=True."""
    from twin.clients import his as H
    assert settings.mcp_deidentify is True   # 안전 기본값
    monkeypatch.setattr(H.HISClient, "fhir_read",
                        lambda self, r, i: {"resourceType": r, "id": i,
                                            "name": [{"family": "홍"}], "birthDate": "1970-01-01"})
    res = _call(mcp_client, "fhir_read", {"resource": "Patient", "resource_id": "px"}, _ADMIN)
    payload = json.loads(_text(res))
    assert payload["data"]["name"] == "[비식별]"
    assert payload["data"]["birthDate"] == "[비식별]"
    assert payload["data"]["id"] == "px"             # 가명 식별자·구조는 보존
    assert payload["meta"]["deidentified"] is True


def test_deid_off_returns_raw_phi_with_flag(mcp_client, monkeypatch):
    """정책 예외(mcp_deidentify=False·관리자 결정)면 원문 반환 + meta.deidentified=False로 명시."""
    from twin.clients import his as H
    monkeypatch.setattr(settings, "mcp_deidentify", False)
    monkeypatch.setattr(H.HISClient, "fhir_read",
                        lambda self, r, i: {"resourceType": r, "id": i, "name": [{"family": "홍"}]})
    res = _call(mcp_client, "fhir_read", {"resource": "Patient", "resource_id": "px"}, _ADMIN)
    payload = json.loads(_text(res))
    assert payload["data"]["name"] == [{"family": "홍"}]   # 원문 전송
    assert payload["meta"]["deidentified"] is False        # 감사에서 식별 가능
