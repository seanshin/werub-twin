"""P0 요청 계측(perf-ux-enhancement.plan) — 라우트 템플릿 집계(비PHI)·HIS 호출 카운트·/metrics 노출."""
from twin import telemetry


def test_aggregation_and_his_counter():
    """begin→record×2→end: 호출수 반환·집계(count·hisCalls·p50/p95)."""
    telemetry.reset()
    tok = telemetry.begin_request()
    telemetry.record_his_call()
    telemetry.record_his_call()
    assert telemetry.end_request(tok, route="/x/{id}", method="GET", dur_ms=10.0) == 2
    tok2 = telemetry.begin_request()
    telemetry.end_request(tok2, route="/x/{id}", method="GET", dur_ms=30.0)
    row = next(r for r in telemetry.snapshot() if r["route"] == "GET /x/{id}")
    assert row["count"] == 2 and row["hisCalls"] == 2
    assert row["p50Ms"] == 30.0 and row["p95Ms"] == 30.0   # 표본 2 → 0.5분위=상위값


def test_record_outside_request_is_noop():
    """요청 컨텍스트 밖(워커) 호출은 무시 — 예외 없음."""
    telemetry.record_his_call()


def test_middleware_duration_header_and_template_only_labels(client, doctor_headers, monkeypatch):
    """응답에 X-Twin-Duration-Ms · 집계 키는 라우트 템플릿만(환자 ID 미포함 — PHI 경계)."""
    telemetry.reset()
    from twin.clients.his import HISClient
    monkeypatch.setattr(HISClient, "fhir_read", lambda self, rt, pid: {"resourceType": "Patient", "id": pid})
    monkeypatch.setattr(HISClient, "fhir_search", lambda self, rt, **kw: {})
    monkeypatch.setattr(HISClient, "bundle_resources", lambda self, b: [])
    monkeypatch.setattr(HISClient, "twin_vitals", lambda self, pid: {"status": "error"})
    r = client.get("/api/v1/patients/PHI-ID-123/pe-risk", headers=doctor_headers)
    assert r.status_code == 200
    assert "X-Twin-Duration-Ms" in r.headers
    routes = [row["route"] for row in telemetry.snapshot()]
    assert any("{patient_id}" in x and x.endswith("/pe-risk") for x in routes)
    assert not any("PHI-ID-123" in x for x in routes)      # 원시 경로 미사용


def test_metrics_exposes_route_aggregates(client, doctor_headers):
    """/metrics에 twin_http_requests_total·duration·his_calls 노출(템플릿 라벨)."""
    telemetry.reset()
    tok = telemetry.begin_request()
    telemetry.record_his_call()
    telemetry.end_request(tok, route="/api/v1/patients/{patient_id}/pe-risk", method="GET", dur_ms=42.0)
    body = client.get("/metrics").text
    assert 'twin_http_requests_total{route="/api/v1/patients/{patient_id}/pe-risk",method="GET"} 1' in body
    assert 'quantile="0.95"' in body
    assert 'twin_http_his_calls_total{route="/api/v1/patients/{patient_id}/pe-risk",method="GET"} 1' in body
