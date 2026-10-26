"""환자 뷰 엔드포인트 — assist(AI설명)·worklist(IDOR·정렬·enrich)·trend·overview(Patient-360)."""
from datetime import datetime, timedelta, timezone


def _obs(text, value):
    return {"code": {"text": text}, "valueQuantity": {"value": value}}


def _patient():
    return {"resourceType": "Patient", "id": "P1", "gender": "male", "birthDate": "1960-01-01",
            "name": [{"text": "홍길동"}], "identifier": [{"system": "urn:mrn", "value": "MRN-9"}]}


# ── /assist (AI 설명·비식별) ──
def _mock_assist_his(monkeypatch):
    from twin.clients.his import HISClient
    by = {"Condition": [{"code": {"text": "제2형 당뇨병"}}], "Observation": [_obs("HbA1c", 7.4)]}
    monkeypatch.setattr(HISClient, "fhir_read", lambda self, rt, pid: _patient())
    monkeypatch.setattr(HISClient, "fhir_search", lambda self, rt, **kw: {"_rtype": rt})
    monkeypatch.setattr(HISClient, "bundle_resources", lambda self, b: by.get(b.get("_rtype"), []))


def test_assist_guidance_deidentified(client, doctor_headers, monkeypatch):
    _mock_assist_his(monkeypatch)
    from twin.clients.ai import AIClient
    monkeypatch.setattr(AIClient, "medical_explain", lambda self, dx: {
        "explanation": "혈당 관리가 중요합니다", "key_points": ["식이", "운동"], "disclaimer": "참고용"})
    r = client.get("/api/v1/patients/P1/assist", headers=doctor_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["guidance"] == "혈당 관리가 중요합니다" and d["keyPoints"] == ["식이", "운동"]
    assert r.json()["meta"]["deidentified"] is True
    assert "홍길동" not in d["context"] and "MRN-9" not in d["context"]   # 비식별


def test_assist_unwraps_json_guidance(client, doctor_headers, monkeypatch):
    _mock_assist_his(monkeypatch)
    from twin.clients.ai import AIClient
    monkeypatch.setattr(AIClient, "medical_explain", lambda self, dx: {
        "explanation": '{"explanation": "정제된 설명", "key_points": ["k1"]}'})
    d = client.get("/api/v1/patients/P1/assist", headers=doctor_headers).json()["data"]
    assert d["guidance"] == "정제된 설명" and d["keyPoints"] == ["k1"]   # JSON 래핑 정제


def test_assist_ai_error_graceful(client, doctor_headers, monkeypatch):
    _mock_assist_his(monkeypatch)
    from twin.clients.ai import AIClient

    def boom(self, dx):
        raise RuntimeError("AI down")
    monkeypatch.setattr(AIClient, "medical_explain", boom)
    d = client.get("/api/v1/patients/P1/assist", headers=doctor_headers).json()["data"]
    assert d["guidance"] is None and "AI 설명 생성 실패" in d["error"]


def test_assist_his_error_502(client, doctor_headers, monkeypatch):
    from twin.clients.his import HISClient
    monkeypatch.setattr(HISClient, "fhir_read",
                        lambda self, rt, pid: (_ for _ in ()).throw(RuntimeError("down")))
    assert client.get("/api/v1/patients/P1/assist", headers=doctor_headers).status_code == 502


# ── /worklist ──
def _seed_patient_twin(twin_id, **state):
    from twin.db import SessionLocal
    from twin.models import Twin
    with SessionLocal() as db:
        db.add(Twin(twin_id=twin_id, twin_type="patient", current_state=state))
        db.commit()


def test_worklist_sorted_and_count(client, doctor_headers):
    _seed_patient_twin("patient-1", patientRef="Patient/1", riskScore=0.3, riskLevel="medium")
    _seed_patient_twin("patient-2", patientRef="Patient/2", riskScore=0.9, riskLevel="high")
    r = client.get("/api/v1/patients/worklist", headers=doctor_headers)
    assert r.status_code == 200
    data = r.json()["data"]
    assert r.json()["meta"]["count"] == 2
    assert data[0]["riskScore"] >= data[1]["riskScore"]      # 위험 내림차순


def test_worklist_idor_blocks_other_clinician(client, doctor_headers):
    """타 의료진 워크리스트 지정은 관리자만(H2 IDOR 차단)."""
    r = client.get("/api/v1/patients/worklist?clinician=dr.other", headers=doctor_headers)
    assert r.status_code == 403 and r.json()["error"]["code"] == "FORBIDDEN"


def test_worklist_with_clinician_enrich(client, doctor_headers, monkeypatch):
    _seed_patient_twin("patient-1", patientRef="Patient/1", riskScore=0.5, riskLevel="medium")
    from twin.clients.his import HISClient
    monkeypatch.setattr(HISClient, "fhir_search", lambda self, rt, **kw: {"_rtype": rt})
    monkeypatch.setattr(HISClient, "bundle_resources", lambda self, b: [
        {"participant": [{"individual": {"reference": "Practitioner/dr.kim"}}]}])
    r = client.get("/api/v1/patients/worklist?with_clinician=true", headers=doctor_headers)
    assert r.status_code == 200
    assert r.json()["data"][0]["caredBy"] == "Practitioner/dr.kim"


# ── /trend ──
def test_patient_trend_points_and_trajectory(client, doctor_headers):
    from twin.db import SessionLocal
    from twin.models import TwinState
    base = datetime.now(timezone.utc) - timedelta(days=10)
    with SessionLocal() as db:
        for i in range(10):
            db.add(TwinState(twin_id="patient-P1", ts=base + timedelta(days=i),
                             state={"riskScore": 0.3 + i * 0.05, "riskLevel": "medium"}))
        db.commit()
    r = client.get("/api/v1/patients/P1/trend", headers=doctor_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["twinId"] == "patient-P1" and len(d["points"]) == 10
    assert "trajectory" in d                                  # 궤적 산출(또는 사유)


def test_patient_trend_empty(client, doctor_headers):
    r = client.get("/api/v1/patients/none/trend", headers=doctor_headers)
    assert r.status_code == 200 and r.json()["meta"]["count"] == 0


# ── /overview (Patient-360) ──
def test_overview_aggregates(client, doctor_headers, monkeypatch):
    from twin.clients.his import HISClient
    from twin.clients.orthanc import OrthancClient
    monkeypatch.setattr(HISClient, "fhir_read", lambda self, rt, pid: _patient())
    monkeypatch.setattr(HISClient, "fhir_search", lambda self, rt, **kw: {"_rtype": rt})
    monkeypatch.setattr(HISClient, "bundle_resources",
                        lambda self, b: [_obs("HbA1c", 7.0)] if b.get("_rtype") == "Observation" else [])
    monkeypatch.setattr(HISClient, "bundle_total", lambda self, b: 3)
    monkeypatch.setattr(OrthancClient, "search_studies", lambda self, **kw: [])
    r = client.get("/api/v1/patients/P1/overview", headers=doctor_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["mrn"] == "MRN-9" and d["demographics"]["sex"] == "male"
    assert d["clinical"]["conditions"] == 3 and "riskProjection" in d
    assert d["imaging"]["count"] == 0
    assert r.json()["meta"]["stored"] is False


def test_overview_his_error_502(client, doctor_headers, monkeypatch):
    from twin.clients.his import HISClient
    monkeypatch.setattr(HISClient, "fhir_read",
                        lambda self, rt, pid: (_ for _ in ()).throw(RuntimeError("down")))
    assert client.get("/api/v1/patients/P1/overview", headers=doctor_headers).status_code == 502


def test_overview_resolves_bed_via_pk_lookup(client, doctor_headers, monkeypatch):
    """A1 성능: 환자 트윈을 PK(patient-{id})로 조회 → bedRef → 병상 해결(풀로드 대체·동작 동일)."""
    from twin.clients.his import HISClient
    from twin.clients.orthanc import OrthancClient
    from twin.db import SessionLocal
    from twin.models import Twin
    with SessionLocal() as db:
        db.add(Twin(twin_id="patient-P1", twin_type="patient",
                    current_state={"patientRef": "Patient/P1", "bedRef": "bed-b1",
                                   "riskScore": 0.7, "riskLevel": "high"}))
        db.add(Twin(twin_id="bed-b1", twin_type="facility",
                    current_state={"ward": "内3", "status": "OCCUPIED"}))
        db.commit()
    monkeypatch.setattr(HISClient, "fhir_read", lambda self, rt, pid: _patient())
    monkeypatch.setattr(HISClient, "fhir_search", lambda self, rt, **kw: {"_rtype": rt})
    monkeypatch.setattr(HISClient, "bundle_resources", lambda self, b: [])
    monkeypatch.setattr(HISClient, "bundle_total", lambda self, b: 0)
    monkeypatch.setattr(OrthancClient, "search_studies", lambda self, **kw: [])
    r = client.get("/api/v1/patients/P1/overview", headers=doctor_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["bed"]["twinId"] == "bed-b1"
    assert d["bed"]["ward"] == "内3" and d["bed"]["status"] == "OCCUPIED"
    assert d["patientTwin"]["riskScore"] == 0.7      # PK로 찾은 환자 트윈 상태 정확


