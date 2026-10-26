"""검사/활력 시계열 테스트 — /patients/{id}/labs · _obs_series · ward series · 데모 보강."""
from twin.clients.his import HISClient
from twin.routers.patients import _obs_series


def _obs(name, value, dt, unit="mg/dL"):
    return {"code": {"text": name}, "valueQuantity": {"value": value, "unit": unit}, "effectiveDateTime": dt}


def _mock_his(monkeypatch, obs):
    monkeypatch.setattr(HISClient, "fhir_read", lambda self, r, i: {"gender": "male", "birthDate": "1958-01-01"})
    monkeypatch.setattr(HISClient, "fhir_search",
                        lambda self, r, **k: {"entry": [{"resource": o} for o in obs]})


# ── _obs_series 헬퍼 ──
def test_obs_series_multidate_per_day_and_isolation():
    obs = [
        _obs("LDL Cholesterol", 142, "2026-06-20T09:00:00Z"),
        _obs("LDL Cholesterol", 150, "2026-06-20T15:00:00Z"),   # 같은날 더 늦음 → 유지
        _obs("LDL Cholesterol", 128, "2026-05-10T09:00:00Z"),
        _obs("HDL Cholesterol", 38, "2026-06-20T09:00:00Z"),
    ]
    series, unit = _obs_series(obs, "ldl")
    assert unit == "mg/dL"
    assert [(p["date"], p["value"]) for p in series] == [("2026-05-10", 128), ("2026-06-20", 150)]
    assert "HDL" not in str(series)   # ldl 키워드가 hdl 미포함


def test_obs_series_empty():
    assert _obs_series([], "ldl") == ([], None)


# ── /labs 엔드포인트 ──
def test_labs_series_endpoint_and_egfr_derivation(client, doctor_headers, monkeypatch):
    obs = [
        _obs("LDL Cholesterol", 142, "2026-06-20T09:00:00Z"),
        _obs("LDL Cholesterol", 128, "2026-05-10T09:00:00Z"),
        _obs("Hemoglobin A1c", 8.2, "2026-06-20T09:00:00Z", "%"),
        _obs("Creatinine", 1.4, "2026-06-20T09:00:00Z"),
        _obs("Creatinine", 1.2, "2026-05-10T09:00:00Z"),
    ]
    _mock_his(monkeypatch, obs)
    r = client.get("/api/v1/patients/P-1/labs", headers=doctor_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    keys = {a["key"] for a in d["analytes"]}
    assert {"ldl", "hba1c", "creatinine", "egfr"} <= keys     # eGFR 파생 포함
    ldl = next(a for a in d["analytes"] if a["key"] == "ldl")
    assert [p["value"] for p in ldl["points"]] == [128, 142]   # 오래된→최신
    egfr = next(a for a in d["analytes"] if a["key"] == "egfr")
    assert len(egfr["points"]) == 2 and all(p["value"] for p in egfr["points"])
    assert d["demoAugmented"] is False                         # 플래그 OFF(기본)
    assert set(d["dates"]) == {"2026-05-10", "2026-06-20"}


def test_labs_series_empty_when_no_labs(client, doctor_headers, monkeypatch):
    _mock_his(monkeypatch, [])
    r = client.get("/api/v1/patients/P-1/labs", headers=doctor_headers)
    assert r.status_code == 200
    assert r.json()["data"]["analytes"] == []


# ── 데모 보강(플래그 ON) ──
def test_labs_series_demo_augmentation(client, doctor_headers, monkeypatch):
    from twin.config import settings
    monkeypatch.setattr(settings, "demo_lab_history", True)
    _mock_his(monkeypatch, [_obs("LDL Cholesterol", 100, "2026-06-20T09:00:00Z")])
    r = client.get("/api/v1/patients/P-1/labs", headers=doctor_headers)
    d = r.json()["data"]
    assert d["demoAugmented"] is True
    ldl = next(a for a in d["analytes"] if a["key"] == "ldl")
    assert len(ldl["points"]) == 3                              # 합성 2 + 실측 1
    assert all(p.get("demo") for p in ldl["points"][:2])        # 과거=합성 라벨
    assert not ldl["points"][-1].get("demo")                    # 최신=실측(라벨 없음)
    assert ldl["points"][-1]["value"] == 100                    # 실측값 보존


# ── ward 활력 시계열 series 필드 ──
def test_ward_vitals_series(client, doctor_headers, monkeypatch):
    vs = [
        {"heartRate": 90, "systolicBp": 130, "diastolicBp": 85, "spo2": 95, "temperature": 37.0, "respiratoryRate": 18, "measuredAt": "2026-06-20T10:00:00Z"},
        {"heartRate": 80, "systolicBp": 120, "diastolicBp": 80, "spo2": 97, "temperature": 36.5, "respiratoryRate": 16, "measuredAt": "2026-06-20T08:00:00Z"},
    ]
    monkeypatch.setattr(HISClient, "twin_vitals",
                        lambda self, pid: {"status": "ok", "data": {"vitalSigns": vs, "latestEws": {"totalScore": 2, "riskLevel": "low"}}})
    r = client.get("/api/v1/organ/ward/P-1", headers=doctor_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["status"] == "ok"
    assert len(d["series"]) == 2
    assert d["series"][0]["heartRate"] == 90      # 최신순(signs[0])
    assert "measuredAt" in d["series"][0]
