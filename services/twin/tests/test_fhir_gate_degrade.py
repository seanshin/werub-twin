"""HIS FHIR 허용목록 게이트(2026-09-03) 부분 열화 — 약물/알레르기 4xx가 전면 502가 되지 않게.

MedicationRequest·AllergyIntolerance가 레거시(역할 게이트)·SMART(허용목록 밖) 양 경로 4xx인
상태에서: /clinical·/overview = 200 부분 열화(표면화) · /drug-check = 게이트 명시 200(오표시 방지).
"""
import httpx

from twin.clients.his import HISClient

_DENIED = ("MedicationRequest", "AllergyIntolerance")


def _patient():
    return {"resourceType": "Patient", "id": "P1", "gender": "male", "birthDate": "1965-01-01"}


def _403(resource):
    req = httpx.Request("GET", f"https://his/fhir/R4/{resource}")
    return httpx.HTTPStatusError("403", request=req, response=httpx.Response(403, request=req))


def _mock_his(monkeypatch, denied=_DENIED):
    def fhir_search(self, rt, **kw):
        if rt in denied:
            raise _403(rt)
        return {"_rtype": rt}
    monkeypatch.setattr(HISClient, "fhir_read", lambda self, rt, pid: _patient())
    monkeypatch.setattr(HISClient, "fhir_search", fhir_search)
    monkeypatch.setattr(HISClient, "bundle_resources",
                        lambda self, b: [{"resourceType": b.get("_rtype")}] if isinstance(b, dict) else [])
    monkeypatch.setattr(HISClient, "bundle_total", lambda self, b: 3)


def test_clinical_partial_degrade_on_med_allergy_gate(client, doctor_headers, monkeypatch):
    """/clinical: 약물·알레르기 4xx → 200 + 빈 목록 + fetchErrors 표면화(진단·환자는 유지)."""
    _mock_his(monkeypatch)
    r = client.get("/api/v1/patients/P1/clinical", headers=doctor_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["conditions"] and d["patient"]["id"] == "P1"
    assert d["medications"] == [] and d["allergies"] == []
    assert set(d["fetchErrors"]) == {"medications", "allergies"}


def test_overview_partial_degrade_on_med_allergy_gate(client, doctor_headers, monkeypatch):
    """/overview(차트 셸 핫패스): 약물·알레르기 카운트 4xx → 200 + None(0과 구분)."""
    from twin.clients.orthanc import OrthancClient
    _mock_his(monkeypatch)
    monkeypatch.setattr(OrthancClient, "search_studies", lambda self, **kw: [])
    r = client.get("/api/v1/patients/P1/overview", headers=doctor_headers)
    assert r.status_code == 200
    cl = r.json()["data"]["clinical"]
    assert cl["conditions"] == 3
    assert cl["medications"] is None and cl["allergies"] is None


def test_drug_check_gate_returns_explicit_note(client, doctor_headers, monkeypatch):
    """/drug-check: 약물 목록 4xx(권한/허용목록) → 502 '일시 오류' 대신 게이트 명시 200."""
    _mock_his(monkeypatch)
    r = client.get("/api/v1/patients/P1/drug-check", headers=doctor_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["result"] is None and "허용목록 게이트" in d["note"]


def test_drug_check_non4xx_still_502(client, doctor_headers, monkeypatch):
    """/drug-check: 권한이 아닌 장애(비 4xx)는 기존대로 502 표면화(오분류 방지)."""
    monkeypatch.setattr(HISClient, "fhir_search",
                        lambda self, rt, **kw: (_ for _ in ()).throw(RuntimeError("down")))
    assert client.get("/api/v1/patients/P1/drug-check", headers=doctor_headers).status_code == 502
