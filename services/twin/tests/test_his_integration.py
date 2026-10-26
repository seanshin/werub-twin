"""HIS 신규 연계 테스트 (A1 서킷노출·A2 동의게이트·A3 일반병동 활력)."""
from twin.clients.his import HISClient


# ── A1: 서킷 메트릭 베이스라인 노출 ──────────────────────────────
def test_known_circuit_pre_registered():
    from twin.circuit import all_states
    # 첫 HIS 호출 전에도 his 서킷이 노출돼야 함(closed=0) → Prometheus 베이스라인
    assert all_states().get("his") == "closed"


# ── A2: 동의 게이트 매핑 ─────────────────────────────────────────
def test_check_consent_mapping():
    from twin.ingest import patient_ingest as P

    class FakeHis:
        def __init__(self, c):
            self._c = c

        def twin_consent(self, pid):
            return self._c

    assert P._check_consent(FakeHis({"consented": True, "recorded": True}), "p") == "granted"
    assert P._check_consent(FakeHis({"consented": False, "recorded": True}), "p") == "denied"
    assert P._check_consent(FakeHis({"consented": False, "recorded": False}), "p") == "unknown"

    class Boom:
        def twin_consent(self, pid):
            raise RuntimeError("HIS down")

    assert P._check_consent(Boom(), "p") == "unknown"   # 실패 시 안전(unknown)


# ── A3: 일반병동 vitals 403(동의필요) 처리 ───────────────────────
def test_twin_vitals_consent_required():
    h = HISClient.__new__(HISClient)        # __init__ 우회(연결 불필요)

    class R403:
        status_code = 403

    h._authed_get = lambda path: R403()
    assert h.twin_vitals("p")["status"] == "consent_required"


def test_twin_vitals_ok():
    h = HISClient.__new__(HISClient)

    class R200:
        status_code = 200

        def raise_for_status(self):
            pass

        def json(self):
            return {"data": {"parameters": {"heartRate": 80, "systolicBp": 120}}}

    h._authed_get = lambda path: R200()
    v = h.twin_vitals("p")
    assert v["status"] == "ok" and v["data"]["parameters"]["heartRate"] == 80


# ── A3: ward 엔드포인트 (consent_required / 캘리브) ───────────────
def test_ward_consent_required(client, doctor_headers, monkeypatch):
    monkeypatch.setattr(HISClient, "twin_vitals", lambda self, pid: {"status": "consent_required"})
    r = client.get("/api/v1/organ/ward/P-1", headers=doctor_headers)
    assert r.status_code == 200 and r.json()["data"]["status"] == "consent_required"


def test_ward_calibrates_from_vitalsigns(client, doctor_headers, monkeypatch):
    # HIS 확정 스키마: data.vitalSigns[](최신순) + data.latestEws(NEWS2)
    monkeypatch.setattr(HISClient, "twin_vitals", lambda self, pid: {"status": "ok", "data": {
        "patientId": pid,
        "vitalSigns": [{"heartRate": 88, "systolicBp": 128, "diastolicBp": 80, "spo2": 96,
                        "measuredAt": "2026-06-10T00:00:00Z"},
                       {"heartRate": 90, "systolicBp": 130}],   # 이전 측정(무시)
        "latestEws": {"totalScore": 3, "riskLevel": "MEDIUM"}}})
    r = client.get("/api/v1/organ/ward/P-1", headers=doctor_headers)
    d = r.json()["data"]
    assert r.status_code == 200 and d["status"] == "ok"
    assert d["twin"]["systolic"] > d["twin"]["diastolic"]      # 최신 vitals로 캘리브
    assert d["cardiac_ap"]["stim_period"] > 0
    assert d["news2Score"] == 3 and d["vitalsCount"] == 2
    assert d["measured"]["heartRate"] == 88                    # vitalSigns[0]


def test_ward_twin_news2_from_vitals(client, doctor_headers, monkeypatch):
    """트윈 자체 NEWS2 산출(전 활력) + HIS latestEws 교차검증(추가 HIS 호출 0)."""
    monkeypatch.setattr(HISClient, "twin_vitals", lambda self, pid: {"status": "ok", "data": {
        "vitalSigns": [{"heartRate": 88, "systolicBp": 128, "spo2": 96, "temperature": 38.5,
                        "respiratoryRate": 22, "measuredAt": "2026-06-21T00:00:00Z"}],
        "latestEws": {"totalScore": 3, "riskLevel": "MEDIUM"}}})
    r = client.get("/api/v1/organ/ward/P-1", headers=doctor_headers)
    d = r.json()["data"]
    tn = d["twinNews2"]
    assert tn["total"] == 3                       # RR22(2)+temp38.5(1) = 3
    assert tn["band"] == "low" and tn["redFlag"] is False
    assert tn["hisAgreement"] is True             # HIS totalScore 3 일치
    assert "consciousness=Alert" in tn["assumed"]  # 의식 활력 부재 가정 표기


def test_ward_no_vitals_skips_calibration(client, doctor_headers, monkeypatch):
    monkeypatch.setattr(HISClient, "twin_vitals",
                        lambda self, pid: {"status": "ok", "data": {"vitalSigns": [], "latestEws": None}})
    r = client.get("/api/v1/organ/ward/P-1", headers=doctor_headers)
    d = r.json()["data"]
    assert r.status_code == 200 and "twin" not in d and "note" in d   # 캘리브 생략·노트


# ── A4-1: 환자 영상 매핑 (HIS DicomStudy) ────────────────────────
def test_twin_imaging_ok_and_403():
    h = HISClient.__new__(HISClient)

    class R200:
        status_code = 200

        def raise_for_status(self):
            pass

        def json(self):
            return {"data": [{"studyUid": "1.2.3", "modality": "CT", "studyDate": "20260607"}]}

    h._authed_get = lambda path: R200()
    v = h.twin_imaging("p")
    assert v["status"] == "ok" and v["studies"][0]["studyUid"] == "1.2.3"

    class R403:
        status_code = 403

    h._authed_get = lambda path: R403()
    assert h.twin_imaging("p")["status"] == "consent_required"


def test_patient_imaging_endpoint(client, doctor_headers, monkeypatch):
    monkeypatch.setattr(HISClient, "twin_imaging", lambda self, pid: {"status": "ok", "studies": [
        {"studyUid": "1.2.840.1", "modality": "CT", "studyDate": "20260607",
         "bodyPart": "CHEST", "seriesCount": 3, "instanceCount": 120}]})
    r = client.get("/api/v1/imaging/patient/P2026-0008", headers=doctor_headers)
    d = r.json()["data"]
    assert r.status_code == 200 and d["status"] == "ok" and d["count"] == 1
    assert d["studies"][0]["studyUid"] == "1.2.840.1"


def test_patient_imaging_consent_required(client, doctor_headers, monkeypatch):
    monkeypatch.setattr(HISClient, "twin_imaging", lambda self, pid: {"status": "consent_required"})
    r = client.get("/api/v1/imaging/patient/P-1", headers=doctor_headers)
    assert r.status_code == 200 and r.json()["data"]["status"] == "consent_required"
