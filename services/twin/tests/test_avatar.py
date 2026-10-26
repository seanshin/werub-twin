"""B단계 다장기 아바타 — base 도출·비PHI(F4)·오버레이 매핑(F3)·활력 enrich/동의·적응 외."""
import json


def _overview(**rp):
    base_rp = {"ascvdCategory": "high", "ascvd10yrPct": 20, "egfr": 55, "ckdStage": "G3a",
               "riskLevel": "high", "pediatric": False}
    base_rp.update(rp)
    return {"data": {"anchor": "Patient/P-1", "riskProjection": base_rp,
                     "alerts": [], "imaging": {"count": 3}}}


def _patch(monkeypatch, ov):
    import twin.routers.patients as pt
    monkeypatch.setattr(pt, "patient_overview", lambda pid, db: ov)


def test_avatar_base_organs(client, doctor_headers, monkeypatch):
    _patch(monkeypatch, _overview())
    r = client.get("/api/v1/patients/P-1/avatar", headers=doctor_headers)
    d = r.json()["data"]
    assert r.status_code == 200
    assert d["organs"]["heart"]["risk"] == "high" and d["organs"]["heart"]["ascvd10yrPct"] == 20
    assert d["organs"]["kidney"]["risk"] == "medium" and d["organs"]["kidney"]["ckdStage"] == "G3a"  # G3a→medium
    assert d["organs"]["lungs"]["risk"] is None  # base 중립
    assert d["organs"]["heart"]["beatBpm"] == 70  # 활력 미enrich 기본
    assert d["overlays"]["imagingCount"] == 3
    assert r.json()["meta"]["vitalsEnriched"] is False


def test_avatar_pediatric_neutral(client, doctor_headers, monkeypatch):
    _patch(monkeypatch, _overview(pediatric=True, ascvdCategory=None))
    d = client.get("/api/v1/patients/P-1/avatar", headers=doctor_headers).json()["data"]
    assert d["organs"]["heart"]["risk"] is None  # 적응 외 → 회색


def test_avatar_overlay_mapping_and_non_phi(client, doctor_headers, monkeypatch):
    # 알림: icu_news2→heart, patient_high_risk→torso, device_risk→미표시. message/target 포함된 원본
    ov = _overview()
    ov["data"]["alerts"] = [
        {"type": "icu_news2", "severity": "high", "target": "mock-001",
         "message": "ICU NEWS2 고위험: 병상 ICU-01"},
        {"type": "patient_high_risk", "severity": "high", "target": "patient-secret",
         "message": "고위험 환자: Patient/secret-id (재입원 0.3)"},
        {"type": "device_risk", "severity": "high", "target": "device-x", "message": "기기"},
    ]
    _patch(monkeypatch, ov)
    body = client.get("/api/v1/patients/P-1/avatar", headers=doctor_headers).json()
    overlays = body["data"]["overlays"]["alerts"]
    organs = {a["organ"] for a in overlays}
    assert organs == {"heart", "torso"}  # device_risk 미표시
    assert body["data"]["organs"]["heart"]["alert"] is True
    # F4: message·target·patientRef 부재 — 알림 오버레이는 {organ,severity,type}만
    raw = json.dumps(body)
    assert "Patient/secret-id" not in raw and "ICU-01" not in raw and "patient-secret" not in raw
    assert all(set(a.keys()) == {"organ", "severity", "type"} for a in overlays)


def test_avatar_vitals_consent_required(client, doctor_headers, monkeypatch):
    _patch(monkeypatch, _overview())
    import twin.routers.patients as pt

    class _HIS:
        def twin_vitals(self, pid):
            return {"status": "consent_required"}
    monkeypatch.setattr(pt, "HISClient", _HIS)
    body = client.get("/api/v1/patients/P-1/avatar?vitals=true", headers=doctor_headers).json()
    assert body["meta"]["vitalsEnriched"] is False
    assert body["meta"]["vitalsReason"] == "consent_required"
    assert body["data"]["organs"]["lungs"]["risk"] is None  # 중립 유지(숨김 아님)


def test_avatar_vitals_enrich(client, doctor_headers, monkeypatch):
    _patch(monkeypatch, _overview())
    import twin.routers.patients as pt

    class _HIS:
        def twin_vitals(self, pid):
            return {"status": "ok", "data": {"vitalSigns": [
                {"heartRate": 92, "respiratoryRate": 22, "spo2": 88}]}}
    monkeypatch.setattr(pt, "HISClient", _HIS)
    d = client.get("/api/v1/patients/P-1/avatar?vitals=true", headers=doctor_headers).json()
    assert d["meta"]["vitalsEnriched"] is True
    assert d["data"]["organs"]["heart"]["beatBpm"] == 92
    assert d["data"]["organs"]["lungs"]["spo2"] == 88 and d["data"]["organs"]["lungs"]["risk"] == "high"  # <90


def test_avatar_disabled(client, doctor_headers, monkeypatch):
    import twin.config as cfg
    monkeypatch.setattr(cfg.settings, "avatar_enabled", False)
    assert client.get("/api/v1/patients/P-1/avatar", headers=doctor_headers).status_code == 404


def test_avatar_physio_integration_non_phi(client, doctor_headers, monkeypatch):
    """A단계: AI 생리 series 연동 + 환자 식별자(name/mrn) AI 미전송."""
    _patch(monkeypatch, _overview())
    import twin.routers.patients as pt

    captured = {}

    class _HIS:
        def fhir_read(self, rt, pid):
            return {"id": pid, "gender": "male", "birthDate": "1958-03-15",
                    "name": [{"text": "홍길동"}], "identifier": [{"value": "P2026-0001"}]}
        def fhir_search(self, rt, **k):
            return {}
        def bundle_resources(self, b):
            return []
    monkeypatch.setattr(pt, "HISClient", _HIS)

    class _AI:
        def physiology(self, payload):
            captured["payload"] = payload
            return {"model": "werub-physio-v1",
                    "series": {"hr": [90, 91], "map": [110], "rr": [18], "spo2": [96],
                               "glucose_mgdl": [158], "cardiac_output_lmin": [5.1]},
                    "drug_response": [{"drug": "metformin", "effect": "glucose_-12%"}],
                    "coupling": ["egfr_pk_cardio", "glucose"], "disclaimer": "참고용"}
    monkeypatch.setattr(pt, "AIClient", _AI)

    body = client.get("/api/v1/patients/P-1/avatar?physio=true", headers=doctor_headers).json()
    ph = body["data"]["physio"]
    assert ph["model"] == "werub-physio-v1" and "egfr_pk_cardio" in ph["coupling"]
    assert ph["series"]["glucose_mgdl"] == [158]
    assert body["data"]["organs"]["heart"]["beatBpm"] == 90  # series HR로 구동 격상
    # 비PHI: name·mrn이 AI payload에 미포함
    import json
    raw = json.dumps(captured["payload"])
    assert "홍길동" not in raw and "P2026-0001" not in raw and "name" not in captured["payload"]


def test_avatar_physio_fallback_on_ai_error(client, doctor_headers, monkeypatch):
    """A단계: AI 미가용 → 0D/정적 폴백(무영향)."""
    _patch(monkeypatch, _overview())
    import twin.routers.patients as pt

    class _HIS:
        def fhir_read(self, rt, pid):
            return {"id": pid, "gender": "male", "birthDate": "1958-03-15"}
        def fhir_search(self, rt, **k):
            return {}
        def bundle_resources(self, b):
            return []

    class _AI:
        def physiology(self, payload):
            raise RuntimeError("AI 다운")
    monkeypatch.setattr(pt, "HISClient", _HIS)
    monkeypatch.setattr(pt, "AIClient", _AI)
    body = client.get("/api/v1/patients/P-1/avatar?physio=true", headers=doctor_headers).json()
    assert body["data"]["physio"]["fallback"] == "0D"
    assert body["data"]["organs"]["heart"]["beatBpm"] == 70  # 정적 유지(무영향)


def test_avatar_stream_relays_frames(client, doctor_headers, monkeypatch):
    """A단계 라이브: physiology/stream NDJSON → SSE meta/frame/done/end 중계 + 비PHI 페이로드."""
    import twin.routers.patients as pt
    captured = {}

    def _payload(pid, db):
        p = {"age": 67, "sex": "male", "conditions": ["ckd"], "meds": ["metformin"],
             "egfr": 55, "vitals": {"sbp": 130}, "horizon_sec": 60, "tick_ms": 200}
        captured["payload"] = p
        return p
    monkeypatch.setattr(pt, "_physio_payload", _payload)

    class _AI:
        def physiology_stream(self, payload):
            yield {"type": "meta", "model": "werub-physio-v1", "coupling": ["glucose"]}
            yield {"type": "frame", "i": 0, "t": 0.0, "values": {"hr": 80, "rr": 16}}
            yield {"type": "done"}
    monkeypatch.setattr(pt, "AIClient", _AI)

    r = client.get("/api/v1/patients/P-1/avatar/stream", headers=doctor_headers)
    assert r.status_code == 200
    assert "text/event-stream" in r.headers["content-type"]
    body = r.text
    assert "event: meta" in body and "werub-physio-v1" in body
    assert "event: frame" in body and '"hr": 80' in body
    assert "event: done" in body and "event: end" in body
    # 비PHI: name/mrn 미포함(페이로드 빌더 계약)
    assert "name" not in captured["payload"] and "mrn" not in captured["payload"]


def test_avatar_stream_error_fallback(client, doctor_headers, monkeypatch):
    """A단계 라이브: AI 스트림 실패 → error+end 이벤트(클라 절차적 폴백)."""
    import twin.routers.patients as pt
    monkeypatch.setattr(pt, "_physio_payload",
                        lambda pid, db: {"age": 70, "sex": "female", "conditions": [], "meds": [], "egfr": 90})

    class _AI:
        def physiology_stream(self, payload):
            raise RuntimeError("ai down")
            yield  # 제너레이터 함수화용(도달 불가)
    monkeypatch.setattr(pt, "AIClient", _AI)

    r = client.get("/api/v1/patients/P-1/avatar/stream", headers=doctor_headers)
    assert r.status_code == 200
    assert "event: error" in r.text and "event: end" in r.text
