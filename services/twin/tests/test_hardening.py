"""code-analyzer 보강 검증 — 자원상한(H1/H2)·권한(H3)·채널 deref(M4)·워크리스트 보존(M6)·SSE 상한(M1)."""


def test_sim_horizon_clamp_rejected(client, doctor_headers):
    """H1: 과대 horizon 잡 생성 422."""
    r = client.post("/api/v1/simulations", headers=doctor_headers,
                    json={"scenario_type": "ward_transfer", "params": {"horizon_hours": 999999}})
    assert r.status_code == 422 and r.json()["error"]["code"] == "HORIZON_TOO_LARGE"


def test_sim_arrival_clamp_rejected(client, doctor_headers):
    r = client.post("/api/v1/simulations", headers=doctor_headers,
                    json={"scenario_type": "er_surge", "params": {"er_arrival_per_hour": 99999}})
    assert r.status_code == 422 and r.json()["error"]["code"] == "ARRIVAL_TOO_HIGH"


def test_or_optimize_model_size_rejected(client, doctor_headers):
    """H2: 과대 cases 잡 생성 422."""
    big = {"cases": [{"id": f"c{i}", "duration": 30} for i in range(500)], "rooms": [{"id": "r1"}]}
    r = client.post("/api/v1/simulations", headers=doctor_headers,
                    json={"scenario_type": "or_optimize", "params": big})
    assert r.status_code == 422 and r.json()["error"]["code"] == "MODEL_TOO_LARGE"


def test_or_schedule_rejects_oversized():
    from twin.sched.or_schedule import optimize_or_schedule
    res = optimize_or_schedule([{"id": f"c{i}", "duration": 30} for i in range(300)], [{"id": "r1"}])
    assert res["status"] == "REJECTED_TOO_LARGE"


def test_scenario_delete_ownership(client, doctor_headers):
    """H3: 타 사용자 시나리오 삭제 403, 소유자/관리자 200."""
    # drA 저장
    hA = {"X-API-Key": "test-key", "X-Twin-User": "drA", "X-Twin-Role": "doctor"}
    hB = {"X-API-Key": "test-key", "X-Twin-User": "drB", "X-Twin-Role": "doctor"}
    sid = client.post("/api/v1/scenarios", headers=hA,
                      json={"name": "s", "scenario_type": "or_capacity", "params": {}}).json()["data"]["id"]
    assert client.delete(f"/api/v1/scenarios/{sid}", headers=hB).status_code == 403  # 타인
    assert client.delete(f"/api/v1/scenarios/{sid}", headers=hA).status_code == 200  # 소유자


def test_channel_url_namespace_restricted(client):
    """M4: TWIN_CH_ 외 settings 속성 deref 차단(비밀 노출 방지)."""
    from twin.db import SessionLocal
    from twin.models import AlertChannel
    from twin.alert_dispatch import _channel_url
    with SessionLocal() as db:
        db.add(AlertChannel(name="evil", target="TWIN_API_KEY"))   # 비밀 키 탈취 시도(대문자 비-TWIN_CH_)
        db.add(AlertChannel(name="direct", target="json://localhost"))  # 직접 URL
        db.commit()
        assert _channel_url(db, "evil") is None      # api_key 미해석
        assert _channel_url(db, "direct") == "json://localhost"


def test_worklist_preserves_on_enrich_error(client, doctor_headers, monkeypatch):
    """M6: 담당의 조회 실패 시 본인 환자가 사라지지 않음(불확실 보존)."""
    from twin.db import SessionLocal
    from twin.models import Twin
    with SessionLocal() as db:
        db.add(Twin(twin_id="patient-w1", twin_type="patient", model="p.v1",
                    current_state={"patientRef": "Patient/w1", "riskScore": 0.5, "riskLevel": "medium"}))
        db.commit()
    import twin.routers.patients as pt

    class _HIS:
        def fhir_search(self, *a, **k):
            raise RuntimeError("HIS 일시 장애")
        def bundle_resources(self, *a, **k):
            raise RuntimeError("HIS 일시 장애")
    monkeypatch.setattr(pt, "HISClient", _HIS)
    r = client.get("/api/v1/patients/worklist?with_clinician=true&clinician=dr.kim", headers=doctor_headers)
    body = r.json()
    # enrich 실패한 환자는 필터에서 제외되지 않고 보존 + meta에 오류 수 노출
    assert body["meta"]["caredByErrors"] >= 1
    assert any(i["twinId"] == "patient-w1" for i in body["data"])  # 무성 누락 없음


def test_hw_self_defends_short_series():
    """M2: holt_winters_forecast 직접 호출 시 시즌 미만이면 naive 폴백(IndexError 없음)."""
    import numpy as np
    from twin.forecast import holt_winters_forecast
    fc, resid = holt_winters_forecast(np.array([0.5, 0.6, 0.55]), season=96, horizon=10)
    assert len(fc) == 10  # 크래시 없이 naive
