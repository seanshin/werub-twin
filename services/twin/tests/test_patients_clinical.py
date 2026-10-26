"""환자 임상 엔드포인트 — clinical·risk-projection·early-warning. HIS mock·실 clinical.project·NEWS2."""
import pytest


def _obs(text, value):
    return {"code": {"text": text}, "valueQuantity": {"value": value}}


def _patient(gender="male", birth="1965-01-01"):
    return {"resourceType": "Patient", "id": "P1", "gender": gender, "birthDate": birth}


_OBS = [_obs("Total Cholesterol", 210), _obs("HDL", 42), _obs("LDL", 150),
        _obs("Creatinine", 1.1), _obs("HbA1c", 7.4)]


@pytest.fixture
def his_mock(monkeypatch):
    """HISClient FHIR/vitals 모킹 — fhir_search는 resourceType 운반, bundle_resources가 분기."""
    from twin.clients.his import HISClient
    by_type = {"Condition": [{"resourceType": "Condition"}],
               "MedicationRequest": [{"resourceType": "MedicationRequest"}, {"resourceType": "MedicationRequest"}],
               "AllergyIntolerance": [], "Observation": _OBS}
    monkeypatch.setattr(HISClient, "fhir_read", lambda self, rt, pid: _patient())
    monkeypatch.setattr(HISClient, "fhir_search", lambda self, rt, **kw: {"_rtype": rt})
    monkeypatch.setattr(HISClient, "bundle_resources", lambda self, b: by_type.get(b.get("_rtype"), []))
    return HISClient


# ── /clinical ──
def test_clinical_aggregates_nonstored(client, doctor_headers, his_mock):
    r = client.get("/api/v1/patients/P1/clinical", headers=doctor_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["patient"]["id"] == "P1"
    assert len(d["medications"]) == 2 and d["allergies"] == []
    assert r.json()["meta"]["stored"] is False


def test_clinical_his_error_502(client, doctor_headers, monkeypatch):
    from twin.clients.his import HISClient

    def boom(self, rt, pid):
        raise RuntimeError("HIS down")
    monkeypatch.setattr(HISClient, "fhir_read", boom)
    r = client.get("/api/v1/patients/P1/clinical", headers=doctor_headers)
    assert r.status_code == 502 and r.json()["error"]["code"] == "HIS_FHIR_ERROR"


# ── /risk-projection ──
def test_risk_projection_base_treatments_vitals(client, doctor_headers, his_mock, monkeypatch):
    monkeypatch.setattr(his_mock, "twin_vitals", lambda self, pid: {"status": "ok", "data": {
        "vitalSigns": [{"systolicBp": 138, "bmi": 28, "measuredAt": "2026-06-21T00:00:00Z"}]}})
    r = client.get("/api/v1/patients/P1/risk-projection", headers=doctor_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    assert "base" in d and d["vitalsUsed"] is True       # 실 SBP/BMI 반영
    assert "treatments" in d and "whatif" not in d        # override 없음


def test_risk_projection_whatif_override(client, doctor_headers, his_mock, monkeypatch):
    monkeypatch.setattr(his_mock, "twin_vitals", lambda self, pid: {"status": "consent_required"})
    r = client.get("/api/v1/patients/P1/risk-projection?ldl=200&smoker=true", headers=doctor_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["vitalsUsed"] is False and "whatif" in d      # 동의 없음 → 활력 미사용, override→whatif


def test_risk_projection_vitals_error_nonblocking(client, doctor_headers, his_mock, monkeypatch):
    """활력 조회 예외는 위험 산출을 막지 않음(가정 폴백)."""
    def boom(self, pid):
        raise RuntimeError("vitals down")
    monkeypatch.setattr(his_mock, "twin_vitals", boom)
    r = client.get("/api/v1/patients/P1/risk-projection", headers=doctor_headers)
    assert r.status_code == 200 and r.json()["data"]["vitalsUsed"] is False


def test_risk_projection_his_error_502(client, doctor_headers, monkeypatch):
    from twin.clients.his import HISClient

    def boom(self, rt, pid):
        raise RuntimeError("down")
    monkeypatch.setattr(HISClient, "fhir_read", boom)
    assert client.get("/api/v1/patients/P1/risk-projection", headers=doctor_headers).status_code == 502


# ── /early-warning ──
def test_early_warning_news2_with_assumptions(client, doctor_headers, monkeypatch):
    from twin.clients.his import HISClient
    monkeypatch.setattr(HISClient, "twin_vitals", lambda self, pid: {"status": "ok", "data": {
        "vitalSigns": [{"respiratoryRate": 22, "spo2": 93, "systolicBp": 100, "heartRate": 110,
                        "temperature": 38.5, "measuredAt": "2026-06-21T01:00:00Z"}]}})
    r = client.get("/api/v1/patients/P1/early-warning", headers=doctor_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["status"] == "ok" and "news2" in d
    assert "consciousness=Alert" in d["news2"]["assumed"]   # 의식수준 부재 가정
    assert "air(no O2)" in d["news2"]["assumed"]            # 산소 부재 가정


def test_early_warning_consent_required(client, doctor_headers, monkeypatch):
    from twin.clients.his import HISClient
    monkeypatch.setattr(HISClient, "twin_vitals", lambda self, pid: {"status": "consent_required"})
    r = client.get("/api/v1/patients/P1/early-warning", headers=doctor_headers)
    assert r.json()["data"]["status"] == "consent_required"


# ── /afib-risk (CHA₂DS₂-VASc · HAS-BLED) ──
def test_afib_risk_autodetect_and_scores(client, doctor_headers, monkeypatch):
    """문제목록에서 CHF·HTN 자동감지 + 나이/성별 → CHA₂DS₂-VASc·HAS-BLED 산출."""
    from twin.clients.his import HISClient
    monkeypatch.setattr(HISClient, "fhir_read", lambda self, rt, pid: {
        "resourceType": "Patient", "id": "P1", "gender": "female", "birthDate": "1950-01-01"})
    monkeypatch.setattr(HISClient, "fhir_search", lambda self, rt, **kw: {"_rtype": rt})
    conds = [{"resourceType": "Condition", "code": {"text": "Congestive heart failure"}},
             {"resourceType": "Condition", "code": {"text": "Essential hypertension"}}]
    monkeypatch.setattr(HISClient, "bundle_resources",
                        lambda self, b: conds if b.get("_rtype") == "Condition" else [])
    monkeypatch.setattr(HISClient, "twin_vitals", lambda self, pid: {"status": "error"})
    r = client.get("/api/v1/patients/P1/afib-risk", headers=doctor_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["detectedConditions"]["chf"] is True and d["detectedConditions"]["hypertension"] is True
    # 76F + CHF + HTN: age≥75(2)+female(1)+chf(1)+htn(1) = 5
    assert d["cha2ds2Vasc"]["score"] == 5 and d["cha2ds2Vasc"]["riskBand"] == "high"
    assert d["hasBled"]["score"] >= 1          # 고령(>65)
    assert r.json()["meta"]["stored"] is False


def test_afib_risk_query_override(client, doctor_headers, monkeypatch):
    """query 오버라이드가 자동감지를 대체(임상의 정정)."""
    from twin.clients.his import HISClient
    monkeypatch.setattr(HISClient, "fhir_read", lambda self, rt, pid: {
        "resourceType": "Patient", "id": "P1", "gender": "male", "birthDate": "1960-01-01"})
    monkeypatch.setattr(HISClient, "fhir_search", lambda self, rt, **kw: {"_rtype": rt})
    monkeypatch.setattr(HISClient, "bundle_resources", lambda self, b: [])
    monkeypatch.setattr(HISClient, "twin_vitals", lambda self, pid: {"status": "error"})
    r = client.get("/api/v1/patients/P1/afib-risk?prior_stroke=true&diabetes=true", headers=doctor_headers)
    d = r.json()["data"]
    # 66M + stroke(2) + DM(1): age65-74(1)+stroke(2)+dm(1) = 4
    assert d["cha2ds2Vasc"]["score"] == 4 and d["cha2ds2Vasc"]["components"]["stroke_tia"] == 2


# ── /inpatient-risk (Padua VTE · KDIGO AKI · AWOL 섬망) ──
def test_inpatient_risk_scores(client, doctor_headers, monkeypatch):
    """문제목록(암) 자동감지·크레아티닌 시계열 AKI·overrides로 VTE/AKI/섬망 산출."""
    from twin.clients.his import HISClient
    monkeypatch.setattr(HISClient, "fhir_read", lambda self, rt, pid: {
        "resourceType": "Patient", "id": "P1", "gender": "male", "birthDate": "1945-01-01"})
    monkeypatch.setattr(HISClient, "fhir_search", lambda self, rt, **kw: {"_rtype": rt})
    cr = [{"resourceType": "Observation", "code": {"text": "Creatinine"},
           "valueQuantity": {"value": v, "unit": "mg/dL"}, "effectiveDateTime": ts}
          for v, ts in [(1.0, "2026-07-01"), (2.4, "2026-07-05")]]
    conds = [{"resourceType": "Condition", "code": {"text": "Lung cancer"}}]
    by = {"Observation": cr, "Condition": conds}
    monkeypatch.setattr(HISClient, "bundle_resources", lambda self, b: by.get(b.get("_rtype"), []))
    r = client.get("/api/v1/patients/P1/inpatient-risk?reduced_mobility=true&disoriented=true", headers=doctor_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    # 81M + 암(3) + 거동제한(3) + ≥70(1) = 7 → 고위험
    assert d["vte"]["score"] == 7 and d["vte"]["riskBand"] == "high"
    assert d["detectedConditions"]["active_cancer"] is True
    # 크레아티닌 1.0→2.4 → AKI Stage 2
    assert d["aki"]["stage"] == 2
    # AWOL: age≥80(1) + disoriented(1) = 2 → 중등도
    assert d["delirium"]["score"] == 2 and d["delirium"]["riskBand"] == "intermediate"
    assert r.json()["meta"]["stored"] is False


def test_inpatient_aki_ignores_urine_creatinine_and_acr(client, doctor_headers, monkeypatch):
    """AKI 병기는 혈청 크레아티닌만 — 요크레아티닌(mg/dL 大)·ACR(비)이 'creatinine' 부분매칭으로
    섞여 거짓 AKI Stage 3를 내면 안 됨(실데이터 ACR 노출 회귀 방지)."""
    from twin.clients.his import HISClient
    monkeypatch.setattr(HISClient, "fhir_read", lambda self, rt, pid: {
        "resourceType": "Patient", "id": "P1", "gender": "male", "birthDate": "1945-01-01"})
    monkeypatch.setattr(HISClient, "fhir_search", lambda self, rt, **kw: {"_rtype": rt})

    def _o(text, v, ts):
        return {"resourceType": "Observation", "code": {"text": text},
                "valueQuantity": {"value": v, "unit": "mg/dL"}, "effectiveDateTime": ts}
    obs = [_o("Creatinine", 1.0, "2026-07-01"),           # 혈청 안정
           _o("Creatinine, urine", 130.0, "2026-07-05"),  # 요Cr(오염원, 최신)
           _o("Albumin/Creatinine ratio", 300.0, "2026-07-05"),  # ACR(오염원)
           _o("Creatinine", 1.1, "2026-07-06")]           # 혈청 안정(최신)
    by = {"Observation": obs, "Condition": []}
    monkeypatch.setattr(HISClient, "bundle_resources", lambda self, b: by.get(b.get("_rtype"), []))
    r = client.get("/api/v1/patients/P1/inpatient-risk", headers=doctor_headers)
    assert r.status_code == 200
    aki = r.json()["data"]["aki"]
    # 혈청 1.0→1.1(안정) → AKI 아님. 요Cr 130·ACR 300에 오염됐다면 Stage 3가 나왔을 것.
    assert aki is not None and aki["stage"] == 0 and aki["riskBand"] == "none"
    assert aki["currentCr"] == 1.1 and aki["baselineCr"] == 1.0


def test_serum_creatinine_filter_discrimination():
    """혈청 크레아티닌 판별 — 요Cr/ACR/청소율 제외, 순수 혈청만 포함."""
    from twin.routers.patients import _is_serum_creatinine

    def _o(text, codings=None):
        c = {"text": text}
        if codings:
            c["coding"] = [{"code": x} for x in codings]
        return {"code": c, "valueQuantity": {"value": 1.0}}
    assert _is_serum_creatinine(_o("Creatinine")) is True
    assert _is_serum_creatinine(_o("Serum Creatinine")) is True
    assert _is_serum_creatinine(_o("Creatinine, urine")) is False
    assert _is_serum_creatinine(_o("Random urine creatinine")) is False
    assert _is_serum_creatinine(_o("Albumin/Creatinine ratio")) is False
    assert _is_serum_creatinine(_o("Creatinine clearance")) is False
    assert _is_serum_creatinine(_o("Creatinine", codings=["2161-8"])) is False  # LOINC 요Cr
    assert _is_serum_creatinine(_o("HbA1c")) is False


def test_liver_risk_scores(client, doctor_headers, monkeypatch):
    """검사값 자동 추출 → FIB-4·MELD-Na. 오염원(direct bili·urine Na·gastrin) 배제 확인."""
    from twin.clients.his import HISClient
    monkeypatch.setattr(HISClient, "fhir_read", lambda self, rt, pid: {
        "resourceType": "Patient", "id": "P1", "gender": "male", "birthDate": "1966-01-01"})  # 60세
    monkeypatch.setattr(HISClient, "fhir_search", lambda self, rt, **kw: {"_rtype": rt})

    def _o(text, v):
        return {"resourceType": "Observation", "code": {"text": text}, "valueQuantity": {"value": v}}
    obs = [_o("AST (SGOT)", 50), _o("ALT (SGPT)", 30), _o("Platelet Count", 150),
           _o("Bilirubin, Total", 3.0), _o("Bilirubin, Direct", 0.4), _o("INR", 1.5),
           _o("Sodium", 130), _o("Sodium, Urine", 90), _o("Creatinine", 1.2),
           _o("Gastrin", 99)]  # 오염원: direct bili·urine Na·gastrin
    monkeypatch.setattr(HISClient, "bundle_resources",
                        lambda self, b: {"Observation": obs}.get(b.get("_rtype"), []))
    r = client.get("/api/v1/patients/P1/liver-risk", headers=doctor_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    # FIB-4: (60×50)/(150×√30)=3.65 高 (AST=50, gastrin 99에 오염 안 됨)
    assert d["fib4"]["score"] == 3.65 and d["fib4"]["riskBand"] == "high"
    # APRI: (50/40)/150×100=0.83 미결정 → FIB-4(high)와 불일치
    assert d["apri"]["score"] == 0.83 and d["apri"]["riskBand"] == "intermediate"
    assert d["fibrosisConcordant"] is False
    # MELD-Na: 총빌리루빈 3.0(direct 0.4 아님)·INR 1.5·Cr 1.2·혈청 Na 130(요Na 90 아님) → 22
    assert d["meldNa"]["score"] == 22 and d["meldNa"]["meldBase"] == 17
    assert r.json()["meta"]["stored"] is False


def test_liver_risk_child_pugh(client, doctor_headers, monkeypatch):
    """Child-Pugh — 혈청 알부민 자동추출(마이크로알부민 오염 배제) + 복수/뇌증 query 등급."""
    from twin.clients.his import HISClient
    monkeypatch.setattr(HISClient, "fhir_read", lambda self, rt, pid: {
        "resourceType": "Patient", "id": "P1", "gender": "male", "birthDate": "1960-01-01"})
    monkeypatch.setattr(HISClient, "fhir_search", lambda self, rt, **kw: {"_rtype": rt})

    def _o(text, v):
        return {"resourceType": "Observation", "code": {"text": text}, "valueQuantity": {"value": v}}
    obs = [_o("Bilirubin, Total", 2.5), _o("Albumin", 3.0), _o("Microalbumin", 45),  # micro 오염원
           _o("INR", 1.8), _o("Creatinine", 1.0)]
    monkeypatch.setattr(HISClient, "bundle_resources",
                        lambda self, b: {"Observation": obs}.get(b.get("_rtype"), []))
    # bili2.5(2)+alb3.0(2·micro 45 오염X)+INR1.8(2)+복수slight(2)+뇌증none(1)=9 → Class B
    r = client.get("/api/v1/patients/P1/liver-risk?ascites=slight", headers=doctor_headers)
    assert r.status_code == 200
    cp = r.json()["data"]["childPugh"]
    assert cp["score"] == 9 and cp["childClass"] == "B"
    assert cp["components"]["albumin"] == 2   # 3.0 g/dL (마이크로알부민 45에 오염 안 됨)


def test_liver_risk_detects_ascites_encephalopathy(client, doctor_headers, monkeypatch):
    """복수·간성뇌증 문제목록 자동감지 → 등급 미입력 시 과소평가 경고(silent none 방지·HIS #11 사전배선)."""
    from twin.clients.his import HISClient
    monkeypatch.setattr(HISClient, "fhir_read", lambda self, rt, pid: {
        "resourceType": "Patient", "id": "P1", "gender": "male", "birthDate": "1960-01-01"})
    monkeypatch.setattr(HISClient, "fhir_search", lambda self, rt, **kw: {"_rtype": rt})

    def _o(text, v):
        return {"resourceType": "Observation", "code": {"text": text}, "valueQuantity": {"value": v}}
    obs = [_o("Bilirubin, Total", 2.5), _o("Albumin", 3.0), _o("INR", 1.8)]
    conds = [{"resourceType": "Condition", "code": {"text": "Ascites"}},
             {"resourceType": "Condition", "code": {"text": "Hepatic encephalopathy"}}]
    by = {"Observation": obs, "Condition": conds}
    monkeypatch.setattr(HISClient, "bundle_resources", lambda self, b: by.get(b.get("_rtype"), []))
    r = client.get("/api/v1/patients/P1/liver-risk", headers=doctor_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["childPughDetected"] == {"ascites": True, "encephalopathy": True}
    # 감지됐으나 등급 query 미입력 → 과소평가 경고에 둘 다
    assert set(d["childPughUngraded"]) == {"복수", "간성뇌증"}
    # 등급 입력하면 경고 해소
    r2 = client.get("/api/v1/patients/P1/liver-risk?ascites=moderate&encephalopathy=grade3-4", headers=doctor_headers)
    assert r2.json()["data"]["childPughUngraded"] == []


def test_pneumonia_confusion_auto_detected(client, doctor_headers, monkeypatch):
    """급성 착란/섬망 문제목록 자동감지 → CURB-65 착란 자동 반영(HIS #11 사전배선)."""
    from twin.clients.his import HISClient
    monkeypatch.setattr(HISClient, "fhir_read", lambda self, rt, pid: {
        "resourceType": "Patient", "id": "P1", "gender": "male", "birthDate": "1945-01-01"})
    monkeypatch.setattr(HISClient, "fhir_search", lambda self, rt, **kw: {"_rtype": rt})
    conds = [{"resourceType": "Condition", "code": {"text": "Acute confusion"}}]
    monkeypatch.setattr(HISClient, "bundle_resources",
                        lambda self, b: {"Condition": conds}.get(b.get("_rtype"), []))
    monkeypatch.setattr(HISClient, "twin_vitals", lambda self, pid: {"status": "consent_required"})
    r = client.get("/api/v1/patients/P1/pneumonia-risk", headers=doctor_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["confusionAutoDetected"] is True
    assert d["curb65"]["components"]["confusion"] == 1   # 자동 반영(age≥65 + confusion = 2)
    assert d["curb65"]["score"] == 2


def test_dvt_risk_wells(client, doctor_headers, monkeypatch):
    """Wells DVT — 문제목록(암·과거 DVT) 자동감지 + 임상 오버라이드."""
    from twin.clients.his import HISClient
    monkeypatch.setattr(HISClient, "fhir_read", lambda self, rt, pid: {"resourceType": "Patient", "id": "P1"})
    monkeypatch.setattr(HISClient, "fhir_search", lambda self, rt, **kw: {"_rtype": rt})
    conds = [{"resourceType": "Condition", "code": {"text": "Metastatic cancer"}},
             {"resourceType": "Condition", "code": {"text": "History of deep vein thrombosis"}}]
    monkeypatch.setattr(HISClient, "bundle_resources",
                        lambda self, b: {"Condition": conds}.get(b.get("_rtype"), []))
    # 암(1)+과거DVT(1)+압통(1)=3 → 고위험·likely
    r = client.get("/api/v1/patients/P1/dvt-risk?tenderness=true", headers=doctor_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["detected"]["malignancy"] is True and d["detected"]["prior_dvt"] is True
    assert d["wellsDvt"]["score"] == 3 and d["wellsDvt"]["threeTier"] == "high"
    assert d["wellsDvt"]["twoTier"] == "likely"


def test_liver_risk_insufficient_labs(client, doctor_headers, monkeypatch):
    """검사값 부재 → None + 안내 노트(거짓 산출 금지)."""
    from twin.clients.his import HISClient
    monkeypatch.setattr(HISClient, "fhir_read", lambda self, rt, pid: {
        "resourceType": "Patient", "id": "P1", "gender": "female", "birthDate": "1970-01-01"})
    monkeypatch.setattr(HISClient, "fhir_search", lambda self, rt, **kw: {"_rtype": rt})
    monkeypatch.setattr(HISClient, "bundle_resources", lambda self, b: [])
    r = client.get("/api/v1/patients/P1/liver-risk", headers=doctor_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["fib4"] is None and d["meldNa"] is None
    assert "FIB-4 불가" in d["fib4Note"] and "MELD-Na 불가" in d["meldNote"]


def test_pneumonia_risk_curb65(client, doctor_headers, monkeypatch):
    """CURB-65 — BUN 자동추출·twin_vitals 활력·나이·착란 오버라이드 → 점수."""
    from twin.clients.his import HISClient
    monkeypatch.setattr(HISClient, "fhir_read", lambda self, rt, pid: {
        "resourceType": "Patient", "id": "P1", "gender": "male", "birthDate": "1945-01-01"})  # 81세
    monkeypatch.setattr(HISClient, "fhir_search", lambda self, rt, **kw: {"_rtype": rt})
    obs = [{"resourceType": "Observation", "code": {"text": "Urea Nitrogen (BUN)"},
            "valueQuantity": {"value": 28, "unit": "mg/dL"}}]
    monkeypatch.setattr(HISClient, "bundle_resources",
                        lambda self, b: {"Observation": obs}.get(b.get("_rtype"), []))
    monkeypatch.setattr(HISClient, "twin_vitals", lambda self, pid: {
        "status": "ok", "data": {"vitalSigns": [
            {"measuredAt": "2026-07-13T09:00:00", "respiratoryRate": 32, "systolicBp": 85}]}})
    # age≥65(1)+BUN28>19(1)+RR32≥30(1)+SBP85<90(1)+confusion(1) = 5
    r = client.get("/api/v1/patients/P1/pneumonia-risk?confusion=true", headers=doctor_headers)
    assert r.status_code == 200
    curb = r.json()["data"]["curb65"]
    assert curb["score"] == 5 and curb["riskBand"] == "high"
    assert curb["missingInputs"] == []
    assert r.json()["meta"]["stored"] is False


def test_pneumonia_risk_consent_gated_vitals(client, doctor_headers, monkeypatch):
    """활력 동의 없으면 vitalsStatus=consent_required, 활력 결측 표면화(과소평가 방지)."""
    from twin.clients.his import HISClient
    monkeypatch.setattr(HISClient, "fhir_read", lambda self, rt, pid: {
        "resourceType": "Patient", "id": "P1", "gender": "male", "birthDate": "1945-01-01"})
    monkeypatch.setattr(HISClient, "fhir_search", lambda self, rt, **kw: {"_rtype": rt})
    monkeypatch.setattr(HISClient, "bundle_resources", lambda self, b: [])
    monkeypatch.setattr(HISClient, "twin_vitals", lambda self, pid: {"status": "consent_required"})
    r = client.get("/api/v1/patients/P1/pneumonia-risk", headers=doctor_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["vitalsStatus"] == "consent_required"
    assert d["curb65"]["score"] == 1        # 나이(81)만 — 나머지 결측
    assert set(d["curb65"]["missingInputs"]) == {"요소(BUN)", "호흡수", "혈압"}


def test_pe_risk_wells(client, doctor_headers, monkeypatch):
    """Wells PE — 문제목록(암·과거 VTE) 자동감지 + 활력(HR>100) + 임상 오버라이드."""
    from twin.clients.his import HISClient
    monkeypatch.setattr(HISClient, "fhir_read", lambda self, rt, pid: {"resourceType": "Patient", "id": "P1"})
    monkeypatch.setattr(HISClient, "fhir_search", lambda self, rt, **kw: {"_rtype": rt})
    conds = [{"resourceType": "Condition", "code": {"text": "Lung cancer"}},
             {"resourceType": "Condition", "code": {"text": "History of pulmonary embolism"}}]
    monkeypatch.setattr(HISClient, "bundle_resources",
                        lambda self, b: {"Condition": conds}.get(b.get("_rtype"), []))
    monkeypatch.setattr(HISClient, "twin_vitals", lambda self, pid: {
        "status": "ok", "data": {"vitalSigns": [{"measuredAt": "2026-07-13T09:00:00", "heartRate": 110}]}})
    # 암(1)+과거VTE(1.5)+HR110>100(1.5)+PE최우선(3) = 7.0 → 고위험·likely
    r = client.get("/api/v1/patients/P1/pe-risk?pe_top_diagnosis=true", headers=doctor_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["detected"]["malignancy"] is True and d["detected"]["prior_vte"] is True
    assert d["wellsPe"]["score"] == 7.0 and d["wellsPe"]["threeTier"] == "high"
    assert d["wellsPe"]["twoTier"] == "likely"
    assert r.json()["meta"]["stored"] is False


def test_pe_risk_vitals_consent_gated(client, doctor_headers, monkeypatch):
    """활력 동의 없으면 vitalsStatus=consent_required, 빈맥 미반영(문제목록만)."""
    from twin.clients.his import HISClient
    monkeypatch.setattr(HISClient, "fhir_read", lambda self, rt, pid: {"resourceType": "Patient", "id": "P1"})
    monkeypatch.setattr(HISClient, "fhir_search", lambda self, rt, **kw: {"_rtype": rt})
    monkeypatch.setattr(HISClient, "bundle_resources", lambda self, b: [])
    monkeypatch.setattr(HISClient, "twin_vitals", lambda self, pid: {"status": "consent_required"})
    r = client.get("/api/v1/patients/P1/pe-risk", headers=doctor_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["vitalsStatus"] == "consent_required"
    assert d["wellsPe"]["score"] == 0.0 and d["wellsPe"]["threeTier"] == "low"


def test_caprini_risk_surgical_vte(client, doctor_headers, monkeypatch):
    """Caprini — 나이·BMI·문제목록(악성종양·과거 VTE) 자동 + 수술 인자 factors query."""
    from twin.clients.his import HISClient
    monkeypatch.setattr(HISClient, "fhir_read", lambda self, rt, pid: {
        "resourceType": "Patient", "id": "P1", "gender": "male", "birthDate": "1955-01-01"})  # 71세
    monkeypatch.setattr(HISClient, "fhir_search", lambda self, rt, **kw: {"_rtype": rt})
    obs = [{"resourceType": "Observation", "code": {"text": "Body Mass Index"},
            "valueQuantity": {"value": 31}}]
    conds = [{"resourceType": "Condition", "code": {"text": "Colon cancer"}},
             {"resourceType": "Condition", "code": {"text": "History of pulmonary embolism"}}]
    by = {"Observation": obs, "Condition": conds}
    monkeypatch.setattr(HISClient, "bundle_resources", lambda self, b: by.get(b.get("_rtype"), []))
    # 71세(2)+BMI31(1)+악성(2)+과거VTE(3)+대수술(2)=10 → 최고위험
    r = client.get("/api/v1/patients/P1/caprini-risk?factors=major_open_surgery", headers=doctor_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    assert set(d["detectedFactors"]) >= {"malignancy", "prior_vte"}
    assert d["caprini"]["score"] == 10 and d["caprini"]["riskBand"] == "highest"
    assert r.json()["meta"]["stored"] is False


def _entry(*resources):
    return {"resourceType": "Bundle", "entry": [{"resource": r} for r in resources]}


def _coded(system, code, **value):
    return {"resourceType": "Observation", "code": {"coding": [{"system": system, "code": code}]}, **value}


def test_liver_risk_consumes_his_smart_childpugh(client, doctor_headers, monkeypatch):
    """HIS SMART 채널: HIS 계산 Child-Pugh(authoritative) 소비 + ascites 등급으로 트윈 파생 완성 + 불일치 판정."""
    from twin.clients.his import HISClient
    CPSYS, HEPSYS = "urn:hospital-run:childpugh", "urn:hospital-run:hepatic"
    monkeypatch.setattr(HISClient, "fhir_read", lambda self, rt, pid: {
        "resourceType": "Patient", "gender": "male", "birthDate": "1960-01-01"})

    def _o(text, v):
        return {"resourceType": "Observation", "code": {"text": text}, "valueQuantity": {"value": v}}
    monkeypatch.setattr(HISClient, "fhir_search", lambda self, rt, **kw: (
        _entry(_o("Bilirubin, Total", 2.5), _o("Albumin", 3.0), _o("INR", 1.8)) if rt == "Observation"
        else _entry()))
    monkeypatch.setattr(HISClient, "smart_fhir_search", lambda self, rt, **kw: (_entry(
        _coded(CPSYS, "child-pugh-score", valueInteger=10),
        _coded(CPSYS, "child-pugh-class", valueString="C"),
        _coded(HEPSYS, "ascites", valueCodeableConcept={"text": "MODERATE"}),
        _coded(HEPSYS, "meld-score", valueInteger=18)) if rt == "Observation" else None))
    r = client.get("/api/v1/patients/P1/liver-risk", headers=doctor_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["childPughHis"]["score"] == 10 and d["childPughHis"]["childClass"] == "C"
    # HIS ascites MODERATE → 트윈 파생 복수 3점 반영 → bili2.5(2)+alb3.0(2)+inr1.8(2)+복수(3)+뇌증none(1)=10 → C
    assert d["childPugh"]["components"]["ascites"] == 3 and d["childPugh"]["childClass"] == "C"
    assert d["childPughMismatch"] is False and d["childPughUngraded"] == []


def test_pneumonia_consumes_his_gcs(client, doctor_headers, monkeypatch):
    """HIS SMART GCS<15 → CURB-65 착란 자동 반영."""
    from twin.clients.his import HISClient
    monkeypatch.setattr(HISClient, "fhir_read", lambda self, rt, pid: {
        "resourceType": "Patient", "gender": "male", "birthDate": "1945-01-01"})
    monkeypatch.setattr(HISClient, "fhir_search", lambda self, rt, **kw: _entry())
    monkeypatch.setattr(HISClient, "smart_fhir_search", lambda self, rt, **kw: _entry(
        _coded("http://loinc.org", "9269-2", valueInteger=12)))
    monkeypatch.setattr(HISClient, "twin_vitals", lambda self, pid: {"status": "consent_required"})
    r = client.get("/api/v1/patients/P1/pneumonia-risk", headers=doctor_headers)
    d = r.json()["data"]
    assert d["consciousness"]["gcs"] == 12 and d["consciousness"]["confused"] is True
    assert d["confusionAutoDetected"] is True and d["curb65"]["components"]["confusion"] == 1


def test_caprini_consumes_his_procedure(client, doctor_headers, monkeypatch):
    """HIS SMART Procedure: 최근 대수술(마취>45분) → Caprini major_open_surgery(2점)+recent_major_surgery(1점)."""
    from datetime import datetime, timedelta, timezone

    from twin.clients.his import HISClient
    start = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()
    end = (datetime.now(timezone.utc) - timedelta(days=3) + timedelta(minutes=90)).isoformat()
    monkeypatch.setattr(HISClient, "fhir_read", lambda self, rt, pid: {
        "resourceType": "Patient", "gender": "male", "birthDate": "1970-01-01"})  # 56세(1점)
    monkeypatch.setattr(HISClient, "fhir_search", lambda self, rt, **kw: _entry())
    monkeypatch.setattr(HISClient, "smart_fhir_search", lambda self, rt, **kw: (_entry(
        {"resourceType": "Procedure", "status": "completed",
         "performedPeriod": {"start": start, "end": end}}) if rt == "Procedure" else None))
    r = client.get("/api/v1/patients/P1/caprini-risk", headers=doctor_headers)
    d = r.json()["data"]
    assert d["recentSurgery"]["majorByDuration"] is True
    assert "major_open_surgery" in d["caprini"]["activeFactors"]
    # 56세(1)+대수술(2)+최근대수술(1)=4 → 고위험
    assert d["caprini"]["score"] == 4 and d["caprini"]["riskBand"] == "high"


def test_caprini_consumes_his_central_line(client, doctor_headers, monkeypatch):
    """HIS SMART Observation central-line(#447) → Caprini central_venous_access(2점)."""
    from twin.clients.his import HISClient
    monkeypatch.setattr(HISClient, "fhir_read", lambda self, rt, pid: {
        "resourceType": "Patient", "gender": "male", "birthDate": "1955-01-01"})  # 71세(2점)
    monkeypatch.setattr(HISClient, "fhir_search", lambda self, rt, **kw: _entry())

    def smart(self, rt, **kw):
        if rt == "Observation":
            return _entry(_coded("urn:hospital-run:device", "central-line", valueString="present"))
        return None   # Procedure
    monkeypatch.setattr(HISClient, "smart_fhir_search", smart)
    r = client.get("/api/v1/patients/P1/caprini-risk", headers=doctor_headers)
    d = r.json()["data"]
    assert d["centralLine"] is True
    assert "central_venous_access" in d["caprini"]["activeFactors"]
    # 71세(2)+중심정맥관(2)=4 → 고위험
    assert d["caprini"]["score"] == 4


def test_early_warning_no_vitals(client, doctor_headers, monkeypatch):
    from twin.clients.his import HISClient
    monkeypatch.setattr(HISClient, "twin_vitals", lambda self, pid: {"status": "ok", "data": {"vitalSigns": []}})
    r = client.get("/api/v1/patients/P1/early-warning", headers=doctor_headers)
    assert r.json()["data"]["status"] == "no_vitals"


def test_early_warning_his_error_502(client, doctor_headers, monkeypatch):
    from twin.clients.his import HISClient

    def boom(self, pid):
        raise RuntimeError("down")
    monkeypatch.setattr(HISClient, "twin_vitals", boom)
    assert client.get("/api/v1/patients/P1/early-warning", headers=doctor_headers).status_code == 502


def test_pe_severity_autodetect_full(client, doctor_headers, monkeypatch):
    """PE 중증도 — 나이·성별·문제목록(암·COPD·섬망)·활력 자동 → PESI V·sPESI 6·C(서브 미정)·R·저혈압 표면화."""
    from twin.clients.his import HISClient
    monkeypatch.setattr(HISClient, "fhir_read", lambda self, rt, pid: {
        "resourceType": "Patient", "id": "P1", "gender": "male", "birthDate": "1945-01-01"})  # 81세
    monkeypatch.setattr(HISClient, "fhir_search", lambda self, rt, **kw: {"_rtype": rt})
    conds = [{"resourceType": "Condition", "code": {"text": "Gastric cancer"}},
             {"resourceType": "Condition", "code": {"text": "COPD"}},
             {"resourceType": "Condition", "code": {"text": "Delirium"}}]
    monkeypatch.setattr(HISClient, "bundle_resources",
                        lambda self, b: {"Condition": conds}.get(b.get("_rtype"), []))
    monkeypatch.setattr(HISClient, "twin_vitals", lambda self, pid: {
        "status": "ok", "data": {"vitalSigns": [
            {"measuredAt": "2026-08-26T09:00:00", "heartRate": 115, "systolicBp": 85,
             "respiratoryRate": 28, "temperature": 35.5, "spo2": 88}]}})
    r = client.get("/api/v1/patients/P1/pe-severity", headers=doctor_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    # PESI: 81+남10+암30+만성폐10+HR20+SBP30+체온20+의식60+SpO2 20 = 281 (RR28<30 → 0)
    assert d["pesi"]["score"] == 281 and d["pesi"]["pesiClass"] == "V"
    assert d["spesi"]["score"] == 6 and d["spesi"]["riskBand"] == "high"
    assert d["detected"] == {"cancer": True, "heart_failure": False,
                             "chronic_lung": True, "altered_mental": True}
    # 혈역학 입력 없음 → C(서브 미정) + RR28>25 → R 수식어 + SBP<90 감별 표면화
    assert d["category"]["category"] == "C" and d["category"]["subcategory"] is None
    assert d["category"]["modifier"] == "R" and d["respiratoryAutoDetected"] is True
    assert d["hypotensionUnclassified"] is True
    assert r.json()["meta"]["stored"] is False


def test_pe_severity_consent_and_overrides(client, doctor_headers, monkeypatch):
    """활력 동의 게이트 → 결측 표면화 · 임상 입력(트로포닌·RV·혈역학)으로 서브분류/D·E."""
    from twin.clients.his import HISClient
    monkeypatch.setattr(HISClient, "fhir_read", lambda self, rt, pid: {
        "resourceType": "Patient", "id": "P1", "gender": "female", "birthDate": "1990-01-01"})  # 36세
    monkeypatch.setattr(HISClient, "fhir_search", lambda self, rt, **kw: {"_rtype": rt})
    monkeypatch.setattr(HISClient, "bundle_resources", lambda self, b: [])
    monkeypatch.setattr(HISClient, "twin_vitals", lambda self, pid: {"status": "consent_required"})
    r = client.get("/api/v1/patients/P1/pe-severity", headers=doctor_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["vitalsStatus"] == "consent_required"
    assert set(d["spesi"]["missingInputs"]) == {"HR", "SBP", "SpO2"}
    assert d["spesi"]["score"] == 0 and d["category"]["category"] == "B"   # 36세·무병력
    # 임상 입력: C2(트로포닌만) · D2(일과성 저혈압+관류저하) · 무증상 → A
    r2 = client.get("/api/v1/patients/P1/pe-severity?troponin_elevated=true&hr=120",
                    headers=doctor_headers)
    assert r2.json()["data"]["category"]["label"] == "C2"    # sPESI 1(HR) → C
    r3 = client.get("/api/v1/patients/P1/pe-severity"
                    "?hypotension_transient=true&hypoperfusion=true", headers=doctor_headers)
    assert r3.json()["data"]["category"]["label"] == "D2"
    r4 = client.get("/api/v1/patients/P1/pe-severity?symptomatic=false", headers=doctor_headers)
    assert r4.json()["data"]["category"]["category"] == "A"
