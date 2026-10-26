"""Glasgow-Blatchford(상부위장관 출혈) — 배점 전사 고정(Blatchford Lancet 2000) + 엔드포인트.

가산 점수 모델 — 밴드 경계 단위 고정이 전사 검증(CURB-65/Caprini와 동일 방식).
"""
from twin.risk.gi_bleed import glasgow_blatchford

_BASE = dict(urea=5.0, hemoglobin=15.0, sbp=120, pulse=80)


def _score(**over):
    kw = {**_BASE, **over}
    return glasgow_blatchford(sex=kw.pop("sex", "M"), **kw)


# ── 밴드 경계(원 논문 표 전사) ──
def test_urea_bands():
    assert _score(urea=6.4)["components"]["urea"] == 0
    assert _score(urea=6.5)["components"]["urea"] == 2
    assert _score(urea=8.0)["components"]["urea"] == 3
    assert _score(urea=10.0)["components"]["urea"] == 4
    assert _score(urea=24.9)["components"]["urea"] == 4
    assert _score(urea=25.0)["components"]["urea"] == 6


def test_hemoglobin_bands_sex_specific():
    # 남성: <10→6 · 10–11.9→3 · 12–12.9→1 · ≥13→0
    assert _score(sex="M", hemoglobin=9.9)["components"]["hemoglobin"] == 6
    assert _score(sex="M", hemoglobin=11.9)["components"]["hemoglobin"] == 3
    assert _score(sex="M", hemoglobin=12.5)["components"]["hemoglobin"] == 1
    assert _score(sex="M", hemoglobin=13.0)["components"]["hemoglobin"] == 0
    # 여성: <10→6 · 10–11.9→1 · ≥12→0 (남성과 다른 밴드)
    assert _score(sex="F", hemoglobin=9.9)["components"]["hemoglobin"] == 6
    assert _score(sex="F", hemoglobin=11.9)["components"]["hemoglobin"] == 1
    assert _score(sex="F", hemoglobin=12.5)["components"]["hemoglobin"] == 0


def test_sbp_pulse_and_binary_items():
    assert _score(sbp=89)["components"]["sbp"] == 3
    assert _score(sbp=95)["components"]["sbp"] == 2
    assert _score(sbp=109)["components"]["sbp"] == 1
    assert _score(sbp=110)["components"]["sbp"] == 0
    assert _score(pulse=100)["components"]["pulse"] == 1
    r = _score(melena=True, syncope=True, hepatic_disease=True, cardiac_failure=True)
    c = r["components"]
    assert (c["melena"], c["syncope"], c["hepatic_disease"], c["cardiac_failure"]) == (1, 2, 2, 2)


def test_max_score_case_and_bands():
    r = glasgow_blatchford(sex="M", urea=26, hemoglobin=9.5, sbp=85, pulse=110,
                           melena=True, syncope=True, hepatic_disease=True, cardiac_failure=True)
    assert r["score"] == 6 + 6 + 3 + 1 + 1 + 2 + 2 + 2 == 23 == r["maxScore"]
    assert r["riskBand"] == "high"
    low = glasgow_blatchford(sex="F", urea=5, hemoglobin=13, sbp=120, pulse=80)
    assert low["score"] == 0 and low["riskBand"] == "low" and "외래" in low["note"]


def test_bun_conversion_and_failsafe():
    r = _score(urea=None, bun=30.0)                       # BUN 30 mg/dL → urea 10.71 mmol/L → 4점
    assert r["ureaMmolL"] == 10.71 and r["components"]["urea"] == 4
    assert glasgow_blatchford(sex="U", **_BASE) is None    # 성별 미상 → Hb 밴드 산출 보류
    assert _score(hemoglobin=None) is None                 # 필수 입력 부재
    assert _score(sbp=-5) is None                          # 비양수(데이터 오류)


# ── 엔드포인트: 자동 소싱 + 오염 방지(Hb vs HbA1c) + 문제목록 감지 ──
def test_gi_bleed_endpoint_auto_and_contamination(client, doctor_headers, monkeypatch):
    from twin.clients.his import HISClient
    obs = [{"code": {"text": "Hemoglobin A1c"}, "valueQuantity": {"value": 7.5}},   # 오염 후보
           {"code": {"text": "Hemoglobin"}, "valueQuantity": {"value": 9.5}},
           {"code": {"text": "BUN (urea nitrogen)"}, "valueQuantity": {"value": 30}}]
    conds = [{"resourceType": "Condition", "code": {"text": "Liver cirrhosis"}},
             {"resourceType": "Condition", "code": {"text": "Congestive heart failure"}}]
    monkeypatch.setattr(HISClient, "fhir_read", lambda self, rt, pid: {
        "resourceType": "Patient", "id": "P1", "gender": "male", "birthDate": "1960-01-01"})
    monkeypatch.setattr(HISClient, "fhir_search", lambda self, rt, **kw: {"_rtype": rt})
    monkeypatch.setattr(HISClient, "bundle_resources",
                        lambda self, b: {"Observation": obs, "Condition": conds}.get(b.get("_rtype"), []))
    monkeypatch.setattr(HISClient, "twin_vitals", lambda self, pid: {"status": "ok", "data": {
        "vitalSigns": [{"measuredAt": "2026-09-01T00:00:00Z", "systolicBp": 85, "heartRate": 110}]}})
    r = client.get("/api/v1/patients/P1/gi-bleed-risk", headers=doctor_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    gbs = d["glasgowBlatchford"]
    assert gbs["components"]["hemoglobin"] == 6, "HbA1c(7.5)가 아닌 Hb(9.5)를 사용해야(오염 방지)"
    assert gbs["components"]["urea"] == 4                  # BUN 30 → 10.71 mmol/L
    assert d["detectedConditions"]["hepatic_disease"] and d["detectedConditions"]["cardiac_failure"]
    assert gbs["components"]["hepatic_disease"] == 2 and gbs["components"]["cardiac_failure"] == 2
    assert gbs["components"]["sbp"] == 3 and gbs["components"]["pulse"] == 1
    assert r.json()["meta"]["stored"] is False


def test_gi_bleed_endpoint_override_and_consent(client, doctor_headers, monkeypatch):
    from twin.clients.his import HISClient
    monkeypatch.setattr(HISClient, "fhir_read", lambda self, rt, pid: {
        "resourceType": "Patient", "id": "P1", "gender": "female", "birthDate": "1970-01-01"})
    monkeypatch.setattr(HISClient, "fhir_search", lambda self, rt, **kw: {"_rtype": rt})
    monkeypatch.setattr(HISClient, "bundle_resources", lambda self, b: [])
    monkeypatch.setattr(HISClient, "twin_vitals", lambda self, pid: {"status": "consent_required"})
    r = client.get("/api/v1/patients/P1/gi-bleed-risk?bun=10&hemoglobin=11&sbp=120&melena=true",
                   headers=doctor_headers)
    d = r.json()["data"]
    assert d["vitalsStatus"] == "consent_required"
    gbs = d["glasgowBlatchford"]
    assert gbs["components"]["melena"] == 1 and gbs["components"]["hemoglobin"] == 1
    assert "맥박" in gbs["missingInputs"]
