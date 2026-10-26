"""HIS 인제스트 — 변환·upsert·방어적 매핑(HISClient mock). 커버리지 하드닝."""
import twin.ingest.patient_ingest as P
from twin.clients.his import HISClient
from twin.db import SessionLocal
from twin.ingest.equipment_ingest import _maintenance_summary, ingest_equipment
from twin.ingest.his_ingest import ingest_beds
from twin.ingest.ops_ingest import _news2_high, ingest_ops
from twin.ingest.patient_ingest import ingest_patients
from twin.models import Twin


def test_news2_high_filters_high_and_non_phi():
    rows = [
        {"admissionId": "A1", "bedNumber": "101", "news2Score": 8, "riskLevel": "HIGH", "patientName": "홍길동"},
        {"admissionId": "A2", "bedNumber": "102", "news2Score": 2, "riskLevel": "LOW", "patientName": "김철수"},
    ]
    out = _news2_high(rows)
    assert len(out) == 1 and out[0]["admissionId"] == "A1" and out[0]["score"] == 8
    assert "patientName" not in out[0]                       # PHI 제외


def test_ingest_beds_creates_facility(client, monkeypatch):
    monkeypatch.setattr(HISClient, "list_beds", lambda self: [
        {"id": "b1", "wardId": "W1", "roomNumber": "101", "bedNumber": "A", "status": "OCCUPIED", "patientId": "p1"},
        {"id": "b2", "ward": "W2", "status": "AVAILABLE"},
        {"no_id": True},                                     # id 없음 → skip
    ])
    res = ingest_beds()
    assert res["ok"] is True and res["count"] == 2
    with SessionLocal() as db:
        t = db.get(Twin, "bed-b1")
        assert t.current_state["status"] == "OCCUPIED" and t.current_state["ward"] == "W1"


def test_ingest_beds_failure_returns_not_ok(client, monkeypatch):
    monkeypatch.setattr(HISClient, "list_beds",
                        lambda self: (_ for _ in ()).throw(RuntimeError("HIS down")))
    res = ingest_beds()
    assert res["ok"] is False and res["count"] == 0


def test_ingest_ops_builds_summary(client, monkeypatch):
    monkeypatch.setattr(HISClient, "icu_beds", lambda self: [
        {"id": "i1", "status": "OCCUPIED", "unitName": "ICU", "bedNumber": "1",
         "admissions": [{"patientId": "p9"}]}])
    monkeypatch.setattr(HISClient, "surgery_rooms", lambda self: [
        {"id": "r1", "name": "OR1", "isActive": True, "_count": {"schedules": 3}},
        {"id": "r2", "name": "OR2", "isActive": False}])
    monkeypatch.setattr(HISClient, "icu_dashboard", lambda self: {"totalBeds": 10, "occupied": 6})
    monkeypatch.setattr(HISClient, "emergency_stats", lambda self: {"current": 12})
    monkeypatch.setattr(HISClient, "emergency_analytics", lambda self: {"avgWaitingTime": 35})
    monkeypatch.setattr(HISClient, "icu_news2", lambda self: [
        {"admissionId": "A1", "bedNumber": "1", "news2Score": 9, "riskLevel": "HIGH"}])
    monkeypatch.setattr(HISClient, "surgery_schedule", lambda self: [])
    res = ingest_ops()
    assert res["ok"] is True
    with SessionLocal() as db:
        ops = db.get(Twin, "ops-summary").current_state
        assert ops["icu"]["total"] == 10 and ops["er"]["current"] == 12
        assert ops["or"]["rooms"] == 2 and ops["or"]["active"] == 1
        assert len(ops["news2_high"]) == 1 and ops["news2_high"][0]["score"] == 9
        assert db.get(Twin, "icu-i1") is not None and db.get(Twin, "or-r1") is not None


def test_ingest_ops_safe_handles_his_failures(client, monkeypatch):
    """일부 HIS 호출 실패 → _safe 기본값 → ops-summary는 여전히 생성(크래시 없음)."""
    def boom(self):
        raise RuntimeError("x")
    for m in ("icu_beds", "surgery_rooms", "icu_dashboard", "emergency_stats",
              "emergency_analytics", "icu_news2", "surgery_schedule"):
        monkeypatch.setattr(HISClient, m, boom)
    res = ingest_ops()
    assert res["ok"] is True
    with SessionLocal() as db:
        assert db.get(Twin, "ops-summary") is not None        # 방어적 — 생성됨


# ── 환자 인제스트(통합) ──
def _adm():
    return [{"patient": {"id": "p1", "dateOfBirth": "1970-01-01", "gender": "male"},
             "id": "e1", "admitDate": "2026-06-01", "bedId": "b1"}]


def test_ingest_patients_happy_non_phi(client, monkeypatch):
    monkeypatch.setattr(P.settings, "patient_ingest_enabled", True)
    monkeypatch.setattr(P.settings, "patient_require_consent", False)
    monkeypatch.setattr(HISClient, "active_admissions", lambda self: _adm())
    monkeypatch.setattr(HISClient, "fhir_search",
                        lambda self, resource, **k: {"total": 2, "entry": [{"resource": {"code": {"text": "DM"}}}]})
    monkeypatch.setattr(P, "_ai_risk",
                        lambda *a, **k: {"riskScore": 0.5, "riskLevel": "medium", "readmissionRisk": 0.3})
    res = ingest_patients()
    assert res["ok"] is True and res["count"] == 1
    with SessionLocal() as db:
        s = db.get(Twin, "patient-p1").current_state
        assert s["riskLevel"] == "medium" and s["bedRef"] == "bed-b1" and s["conditionsCount"] == 2
        assert "dateOfBirth" not in s and "gender" not in s         # PHI 화이트리스트


def test_ingest_patients_consent_denied_skips(client, monkeypatch):
    monkeypatch.setattr(P.settings, "patient_ingest_enabled", True)
    monkeypatch.setattr(P.settings, "patient_require_consent", True)
    monkeypatch.setattr(HISClient, "active_admissions", lambda self: _adm())
    monkeypatch.setattr(P, "_check_consent", lambda his, pid: "denied")
    assert ingest_patients()["count"] == 0


def test_ingest_patients_disabled(client, monkeypatch):
    monkeypatch.setattr(P.settings, "patient_ingest_enabled", False)
    assert ingest_patients()["skipped"] == "disabled"


# ── 기기 인제스트(통합) + 정비요약 ──
def test_maintenance_summary_counts_failures():
    logs = [{"date": "2026-06-01", "type": "정기점검"},
            {"date": "2026-06-10", "description": "압축기 고장 수리"}]
    last, failures = _maintenance_summary(logs)
    assert failures == 1 and last is not None


def test_ingest_equipment_happy(client, monkeypatch):
    monkeypatch.setattr(HISClient, "list_equipment", lambda self: [
        {"id": "eq1", "name": "Ventilator", "status": "ACTIVE",
         "maintenanceLogs": [{"date": "2026-06-10", "note": "breakdown 교체"}]}])
    res = ingest_equipment()
    assert res["ok"] is True and res["count"] == 1
    with SessionLocal() as db:
        s = db.get(Twin, "device-eq1").current_state
        assert s["failureCount"] == 1 and "riskLevel" in s


def test_ingest_equipment_failure(client, monkeypatch):
    monkeypatch.setattr(HISClient, "list_equipment",
                        lambda self: (_ for _ in ()).throw(RuntimeError("down")))
    assert ingest_equipment()["ok"] is False
