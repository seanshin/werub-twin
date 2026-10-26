"""BISAP(급성 췌장염 조기 사망위험) — 배점 전사 고정(Wu Gut 2008) + SIRS 판정 + 엔드포인트."""
from twin.risk.pancreatitis import bisap, sirs_count


# ── SIRS 판정(ACCP/SCCM 표준·결측=미충족·미평가) ──
def test_sirs_count_thresholds():
    n, ev = sirs_count(temperature=38.5, pulse=95, resp_rate=22, wbc=13.0)
    assert (n, ev) == (4, 4)
    n, ev = sirs_count(temperature=36.5, pulse=80, resp_rate=16, wbc=8.0)
    assert (n, ev) == (0, 4)
    assert sirs_count(temperature=35.9)[0] == 1        # 저체온도 충족
    assert sirs_count(wbc=3.9)[0] == 1                 # 백혈구감소도 충족
    assert sirs_count(paco2=30)[0] == 1                # RR 대신 PaCO₂<32
    assert sirs_count() == (0, 0)                      # 전 결측 → 미평가


# ── BISAP 구성 항목(각 1점·max 5) ──
def test_bisap_components_and_bands():
    # 전 항목 충족: BUN>25·의식변화·SIRS≥2·>60세·흉수 → 5점 high
    r = bisap(age=70, bun=30, impaired_mental=True, pleural_effusion=True,
              temperature=38.5, pulse=100, resp_rate=24, wbc=15)
    assert r["score"] == 5 == r["maxScore"] and r["riskBand"] == "high"
    assert r["sirsCount"] == 4 and r["sirsEvaluated"] == 4
    # 경계: BUN 25는 미충족(>25) · 60세는 미충족(>60) · SIRS 1개는 미충족(≥2)
    r = bisap(age=60, bun=25, impaired_mental=False, temperature=38.5, pulse=80,
              resp_rate=16, wbc=8)
    assert r["score"] == 0 and r["riskBand"] == "low"
    # sirs 오버라이드 우선(자동 판정 무시)
    r = bisap(age=50, sirs=True, temperature=36.5, pulse=70, resp_rate=14, wbc=7)
    assert r["components"]["sirs"] == 1 and r["sirsCount"] is None


def test_bisap_failsafe_and_missing():
    assert bisap(age=None) is None                     # 나이 필수
    r = bisap(age=70)                                  # 전 항목 결측 → age60만 1점·결측 표면화
    assert r["score"] == 1
    assert "BUN" in r["missingInputs"] and "의식상태" in r["missingInputs"]
    assert any("SIRS" in m for m in r["missingInputs"])


# ── 엔드포인트: 자동 소싱(BUN·WBC·활력·의식) + 흉수 감지 + WBC 오염 방지 ──
def test_pancreatitis_endpoint_auto(client, doctor_headers, monkeypatch):
    from twin.clients.his import HISClient
    obs = [{"code": {"text": "Leukocyte esterase (urine)"}, "valueQuantity": {"value": 500}},  # 오염 후보
           {"code": {"text": "WBC"}, "valueQuantity": {"value": 15.0}},
           {"code": {"text": "BUN"}, "valueQuantity": {"value": 30}}]
    conds = [{"resourceType": "Condition", "code": {"text": "Pleural effusion (J90)"}}]
    monkeypatch.setattr(HISClient, "fhir_read", lambda self, rt, pid: {
        "resourceType": "Patient", "id": "P1", "gender": "male", "birthDate": "1950-01-01"})
    monkeypatch.setattr(HISClient, "fhir_search", lambda self, rt, **kw: {"_rtype": rt})
    monkeypatch.setattr(HISClient, "smart_fhir_search", lambda self, rt, **kw: None)  # SMART 미설정
    monkeypatch.setattr(HISClient, "bundle_resources",
                        lambda self, b: {"Observation": obs, "Condition": conds}.get((b or {}).get("_rtype"), []))
    monkeypatch.setattr(HISClient, "twin_vitals", lambda self, pid: {"status": "ok", "data": {
        "vitalSigns": [{"measuredAt": "2026-09-01T00:00:00Z", "temperature": 38.6,
                        "heartRate": 105, "respiratoryRate": 24}]}})
    r = client.get("/api/v1/patients/P1/pancreatitis-risk", headers=doctor_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    b = d["bisap"]
    # BUN 30>25(1) + SIRS 4/4(1) + 75세>60(1) + 흉수 감지(1) = 4점 high (의식은 SMART 미설정→미평가)
    assert b["components"]["bun"] == 1 and b["components"]["sirs"] == 1
    assert b["components"]["age60"] == 1 and b["components"]["pleural_effusion"] == 1
    assert b["score"] == 4 and b["riskBand"] == "high"
    assert b["sirsCount"] == 4, "WBC 15(오염 아닌 혈액 WBC) 포함 4항목 충족이어야"
    assert d["pleuralEffusionDetected"] is True
    assert r.json()["meta"]["stored"] is False


def test_pancreatitis_endpoint_override_consent(client, doctor_headers, monkeypatch):
    from twin.clients.his import HISClient
    monkeypatch.setattr(HISClient, "fhir_read", lambda self, rt, pid: {
        "resourceType": "Patient", "id": "P1", "gender": "female", "birthDate": "1980-01-01"})
    monkeypatch.setattr(HISClient, "fhir_search", lambda self, rt, **kw: {"_rtype": rt})
    monkeypatch.setattr(HISClient, "smart_fhir_search", lambda self, rt, **kw: None)
    monkeypatch.setattr(HISClient, "bundle_resources", lambda self, b: [])
    monkeypatch.setattr(HISClient, "twin_vitals", lambda self, pid: {"status": "consent_required"})
    r = client.get("/api/v1/patients/P1/pancreatitis-risk?sirs=true&impaired_mental=true&bun=40",
                   headers=doctor_headers)
    d = r.json()["data"]
    assert d["vitalsStatus"] == "consent_required"
    # 46세(0) + BUN(1) + 의식(1) + SIRS 오버라이드(1) = 3점 high
    assert d["bisap"]["score"] == 3 and d["bisap"]["riskBand"] == "high"
