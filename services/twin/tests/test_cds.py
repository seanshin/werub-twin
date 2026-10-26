"""CDS Hooks — discovery(공개)·HMAC Bearer 인증(503/401)·위험카드·launch링크·degrade. 비PHI."""
import hashlib
import hmac

_SECRET = "cds-secret-xyz"


def _bearer():
    sig = hmac.new(_SECRET.encode(), b"cds-hooks", hashlib.sha256).hexdigest()
    return {"Authorization": f"Bearer {sig}"}


def test_discovery_public(client):
    r = client.get("/cds-services")                         # 공개(비PHI 서비스 목록)
    assert r.status_code == 200
    svc = r.json()["services"][0]
    assert svc["hook"] == "patient-view" and svc["id"] == "twin-patient-view"


def test_patient_view_no_secret_503(client, monkeypatch):
    from twin.config import settings
    monkeypatch.setattr(settings, "twin_launch_secret", "")
    r = client.post("/cds-services/twin-patient-view", json={"context": {"patientId": "p1"}})
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "NO_SECRET"


def test_patient_view_bad_bearer_401(client, monkeypatch):
    from twin.config import settings
    monkeypatch.setattr(settings, "twin_launch_secret", _SECRET)
    r = client.post("/cds-services/twin-patient-view", json={"context": {"patientId": "p1"}},
                    headers={"Authorization": "Bearer wrong"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "UNAUTH"


def test_patient_view_no_patient_empty_cards(client, monkeypatch):
    from twin.config import settings
    monkeypatch.setattr(settings, "twin_launch_secret", _SECRET)
    r = client.post("/cds-services/twin-patient-view", json={"context": {}}, headers=_bearer())
    assert r.status_code == 200 and r.json()["cards"] == []     # patientId 없음


def test_patient_view_risk_card_and_launch(client, monkeypatch):
    """유효 Bearer + 환자 → 비PHI 위험 카드(ASCVD/eGFR) + Patient-360 launch 링크."""
    from twin.config import settings
    monkeypatch.setattr(settings, "twin_launch_secret", _SECRET)
    from twin.clients.his import HISClient
    monkeypatch.setattr(HISClient, "fhir_read", lambda self, rt, pid: {"resourceType": "Patient", "id": pid})
    monkeypatch.setattr(HISClient, "fhir_search", lambda self, rt, **kw: {"entry": []})
    monkeypatch.setattr(HISClient, "bundle_resources", lambda self, b: [])
    from twin.routers import cds
    monkeypatch.setattr(cds, "_factors", lambda patient, obs: {})
    monkeypatch.setattr(cds.clinical, "project", lambda **kw: {
        "riskLevel": "high", "ascvdCategory": "high", "ascvd10yrPct": 22.5,
        "ukpdsChd10yrPct": 18.0, "egfr": 55, "ckdStage": "G3a", "riskIndex": 0.7,
        "disclaimer": "참고용", "pediatric": False})
    r = client.post("/cds-services/twin-patient-view",
                    json={"context": {"patientId": "p1", "userId": "Practitioner/u1"}}, headers=_bearer())
    assert r.status_code == 200
    card = r.json()["cards"][0]
    assert "ASCVD 22.5%" in card["summary"] and "UKPDS 18.0%" in card["summary"]
    assert card["indicator"] == "critical"                  # ascvdCategory high
    link = card["links"][0]["url"]
    assert "/patient/p1?t=" in link                          # launch 토큰 동봉
    # 비PHI: 카드에 환자 이름/MRN 미포함(요약은 위험지표만)
    assert "Patient" not in card["summary"]


def test_patient_view_degrades_on_his_error(client, monkeypatch):
    from twin.config import settings
    monkeypatch.setattr(settings, "twin_launch_secret", _SECRET)
    from twin.clients.his import HISClient

    def boom(self, rt, pid):
        raise RuntimeError("HIS down")
    monkeypatch.setattr(HISClient, "fhir_read", boom)
    r = client.post("/cds-services/twin-patient-view",
                    json={"context": {"patientId": "p1"}}, headers=_bearer())
    assert r.status_code == 200
    assert "일시 불가" in r.json()["cards"][0]["summary"]      # degrade 카드
