"""장기/생체 트윈 라우터 — /icu·/ward 캘리브레이션·동의게이트·degrade. HIS mock·require_api_key."""
import pytest


def test_organ_requires_api_key(client):
    assert client.get("/api/v1/organ/icu").status_code == 401


def test_icu_organ_calibration_filters(client, doctor_headers, monkeypatch):
    """유효 NEWS2(HR·SBP)만 트윈 산출, 결측·비dict는 제외."""
    from twin.clients.his import HISClient
    monkeypatch.setattr(HISClient, "icu_news2", lambda self: [
        {"bedNumber": "ICU-1", "admissionId": "A1", "news2Score": 7, "riskLevel": "high",
         "parameters": {"heartRate": 110, "systolicBp": 90, "spo2": 94, "temperature": 38.1}},
        {"bedNumber": "ICU-2", "parameters": {"heartRate": None, "systolicBp": 120}},  # HR 결측 → 제외
        "not-a-dict",                                                                   # 비dict → 제외
    ])
    r = client.get("/api/v1/organ/icu", headers=doctor_headers)
    assert r.status_code == 200
    data = r.json()["data"]
    assert len(data) == 1
    e = data[0]
    assert e["bed"] == "ICU-1" and e["news2Score"] == 7
    assert e["measured"]["hr"] == 110
    assert "twin" in e and "cardiac_ap" in e and "stim_period" in e["cardiac_ap"]
    assert r.json()["meta"]["stored"] is False


def test_icu_organ_degrades_on_his_error(client, doctor_headers, monkeypatch):
    from twin.clients.his import HISClient

    def boom(self):
        raise RuntimeError("HIS down")
    monkeypatch.setattr(HISClient, "icu_news2", boom)
    r = client.get("/api/v1/organ/icu", headers=doctor_headers)
    assert r.status_code == 200
    assert r.json()["data"] == [] and r.json()["meta"]["degraded"] is True


def test_ward_consent_required(client, doctor_headers, monkeypatch):
    from twin.clients.his import HISClient
    monkeypatch.setattr(HISClient, "twin_vitals", lambda self, pid: {"status": "consent_required"})
    r = client.get("/api/v1/organ/ward/p1", headers=doctor_headers)
    assert r.status_code == 200
    assert r.json()["data"]["status"] == "consent_required"
    assert "동의" in r.json()["meta"]["note"]


def test_ward_error_degrades(client, doctor_headers, monkeypatch):
    from twin.clients.his import HISClient

    def boom(self, pid):
        raise RuntimeError("down")
    monkeypatch.setattr(HISClient, "twin_vitals", boom)
    r = client.get("/api/v1/organ/ward/p1", headers=doctor_headers)
    assert r.status_code == 200
    assert r.json()["data"]["status"] == "error" and r.json()["meta"]["degraded"] is True


def test_ward_ok_with_vitals_twin_news2(client, doctor_headers, monkeypatch):
    """vitals 있으면 twinNews2(HIS EWS 교차검증)·심혈관 캘리브 산출."""
    from twin.clients.his import HISClient
    monkeypatch.setattr(HISClient, "twin_vitals", lambda self, pid: {"data": {
        "vitalSigns": [{"heartRate": 95, "systolicBp": 105, "diastolicBp": 70, "spo2": 95,
                        "temperature": 37.2, "respiratoryRate": 20, "consciousness": "A",
                        "isAbnormal": True, "measuredAt": "2026-06-21T00:00:00Z"}],
        "latestEws": {"totalScore": 3, "riskLevel": "medium"}}})
    r = client.get("/api/v1/organ/ward/p1", headers=doctor_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["status"] == "ok" and d["vitalsCount"] == 1
    assert d["measured"]["heartRate"] == 95
    assert "twinNews2" in d and "hisAgreement" in d["twinNews2"]   # HIS EWS 일치 여부 산출
    assert "twin" in d and "cardiac_ap" in d


def test_ward_ok_without_hr_sbp_skips_calib(client, doctor_headers, monkeypatch):
    from twin.clients.his import HISClient
    monkeypatch.setattr(HISClient, "twin_vitals", lambda self, pid: {"data": {
        "vitalSigns": [{"spo2": 97, "temperature": 36.8}], "latestEws": {}}})
    r = client.get("/api/v1/organ/ward/p1", headers=doctor_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["status"] == "ok" and "twin" not in d
    assert "캘리브 생략" in d["note"]


def test_ecg_synthetic_signal_clamped(client, doctor_headers):
    pytest.importorskip("neurokit2")
    r = client.get("/api/v1/organ/ecg?hr=300&duration=1", headers=doctor_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["hr"] == 200 and d["duration"] == 2.0          # 클램프(30~200, 2~10)
    assert isinstance(d["ecg"], list) and len(d["ecg"]) > 0
