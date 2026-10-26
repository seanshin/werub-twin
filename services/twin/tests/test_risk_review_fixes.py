"""위험엔진 코드리뷰(2026-09-03) 확정 결함 수정 회귀 테스트.

수정 10건: afib Query 센티널 → HAS-BLED 자동인자 유실 / whatif inputs 에코 불완전 /
eGFR 침묵 남성 폴백 / PCE 음수 정의역 500 / Child-Pugh 미인식 등급 무언 강등 /
PREVENT 30년식 연령 외삽 / UKPDS 유병기간 항 / 임신 적응 게이트 데드코드 /
trend 24h 윈도 허위 표기 / CDS 카드 None 보간.
"""
import hashlib
import hmac

from twin.risk.clinical import egfr_ckd_epi_2021, project, whatif
from twin.risk.clinical_pce import ascvd_pce_10yr, ukpds56_chd_10yr
from twin.risk.clinical_prevent import prevent_risk
from twin.risk.liver import child_pugh

_PROJ = dict(age=55, sex="M", creatinine=1.0, total_chol=210, hdl=42, sbp=150,
             hba1c=8.0, diabetes=True, bmi=35.0, triglycerides=200.0)


# ── eGFR: 성별 불명 → None(침묵 남성 폴백 금지·타 계산기 정책 정합) ──
def test_egfr_unknown_sex_returns_none():
    assert egfr_ckd_epi_2021(1.3, 72, "unknown") is None
    assert egfr_ckd_epi_2021(1.3, 72, "U") is None
    # 명확한 성별은 산출(여성 < 남성: 성별특이 계수 실적용 확인)
    f, m = egfr_ckd_epi_2021(1.3, 72, "female"), egfr_ckd_epi_2021(1.3, 72, "male")
    assert f is not None and m is not None and f < m


# ── PCE: 음수/0 검사값 → None(math domain 500 방지) ──
def test_pce_negative_inputs_return_none_not_crash():
    assert ascvd_pce_10yr(age=55, sex="M", total_chol=-5, hdl=45, sbp=120) is None
    assert ascvd_pce_10yr(age=55, sex="M", total_chol=210, hdl=-1, sbp=120) is None
    assert ascvd_pce_10yr(age=55, sex="M", total_chol=210, hdl=45, sbp=-10) is None


# ── PREVENT: 30년식 유효연령 30~59(Khan 2024) — 60+ 외삽 거부, 10년식은 79까지 ──
def test_prevent_30yr_age_gate():
    kw = dict(sex="F", total_chol=200, hdl=45, sbp=160, egfr=90, diabetes=True, treated_bp=True)
    assert prevent_risk(age=65, horizon=30, outcome="ascvd", **kw) is None
    assert prevent_risk(age=65, horizon=10, outcome="ascvd", **kw) is not None
    assert prevent_risk(age=50, horizon=30, outcome="ascvd", **kw) is not None


# ── UKPDS 56: 유병기간 반영(제공 시 위험↑·미제공은 기존 T=0 유지·음수는 거부) ──
def test_ukpds_duration_monotonic_and_default_unchanged():
    kw = dict(age=60, sex="M", hba1c=8.0, sbp=150, total_chol=210, hdl=42)
    base = ukpds56_chd_10yr(**kw)
    dur10 = ukpds56_chd_10yr(dm_duration_years=10, **kw)
    assert base is not None and dur10 is not None and dur10 > base
    assert ukpds56_chd_10yr(dm_duration_years=0, **kw) == base
    assert ukpds56_chd_10yr(dm_duration_years=-1, **kw) is None


# ── Child-Pugh: tense=3점 등재 + 미인식 등급 무언 강등 금지(표면화) ──
def test_child_pugh_tense_and_unrecognized_grade():
    labs = dict(bilirubin=2.5, albumin=3.0, inr=1.8)
    r = child_pugh(ascites="tense", encephalopathy="grade3-4", **labs)
    assert r["components"]["ascites"] == 3 and r["unrecognizedGrades"] is None
    bad = child_pugh(ascites="oops-typo", encephalopathy="none", **labs)
    assert bad["unrecognizedGrades"] == ["ascites"]
    assert "미인식" in bad["note"]           # 1점(none) 가정 경고 표기


# ── whatif: inputs 에코가 전 입력 보존 → 무관 입력 기본값 회귀·델타 오염 방지 ──
def test_whatif_preserves_extended_inputs():
    base = project(**_PROJ)
    inp = base["inputs"]
    assert inp["bmi"] == 35.0 and inp["triglycerides"] == 200.0 and inp["treated_bp"] is False
    wf = whatif(base, {"sbp": 130, "treated_bp": True})
    after_inp = wf["after"]["inputs"]
    assert after_inp["bmi"] == 35.0          # BP 개입에 유령 BMI 회귀 없음
    assert after_inp["triglycerides"] == 200.0
    # HF 위험(BMI 민감)은 BP 외 요인 불변 — 재투영 결과 존재
    assert wf["after"]["preventHf10yrPct"] is not None


# ── 임신: 적응 게이트 결선 — CVD 위험% 미산출 + 표준 사유 ──
def test_project_pregnant_gates_cvd_models():
    r = project(pregnant=True, **_PROJ)
    assert r["applicability"]["pregnant"] is True
    assert r["applicability"]["ascvd"]["applicable"] is False
    assert r["ascvd10yrPct"] is None and r["preventAscvd10yrPct"] is None
    assert r["kcvdAscvd10yrPct"] is None and r["ukpdsChd10yrPct"] is None
    assert "임신" in (r["note"] or "")
    # 비임신 동일 입력은 산출(게이트가 임신에만 작동)
    assert project(**_PROJ)["ascvd10yrPct"] is not None


# ── afib: HAS-BLED 자동인자(조절안된 HTN·신기능) 실결선 — Query 센티널 회귀 방지 ──
def test_afib_hasbled_auto_factors_wired(client, doctor_headers, monkeypatch):
    from twin.clients.his import HISClient
    obs = [{"code": {"text": "Creatinine"}, "valueQuantity": {"value": 3.5}},  # eGFR<30
           {"code": {"text": "Total Cholesterol"}, "valueQuantity": {"value": 210}},
           {"code": {"text": "HDL"}, "valueQuantity": {"value": 42}}]
    monkeypatch.setattr(HISClient, "fhir_read", lambda self, rt, pid: {
        "resourceType": "Patient", "id": "P1", "gender": "male", "birthDate": "1950-01-01"})
    monkeypatch.setattr(HISClient, "fhir_search", lambda self, rt, **kw: {"_rtype": rt})
    monkeypatch.setattr(HISClient, "bundle_resources",
                        lambda self, b: obs if b.get("_rtype") == "Observation" else [])
    monkeypatch.setattr(HISClient, "twin_vitals", lambda self, pid: {"status": "ok", "data": {
        "vitalSigns": [{"measuredAt": "2026-09-01T00:00:00Z", "systolicBp": 175}]}})
    r = client.get("/api/v1/patients/P1/afib-risk", headers=doctor_headers)
    assert r.status_code == 200
    hb = r.json()["data"]["hasBled"]
    # 고령(>65) + 조절안된 HTN(SBP 175>160) + 비정상 신기능(eGFR<30) = 자동 3인자
    assert hb["components"]["hypertension"] == 1, "SBP>160 자동인자 유실(Query 센티널 회귀)"
    assert hb["components"]["renal"] == 1
    assert hb["components"]["elderly"] == 1 and hb["score"] >= 3


# ── risk-projection: 가임연령 여성 임신 감지(문제목록) → 적응 게이트 ──
def test_risk_projection_pregnancy_detection(client, doctor_headers, monkeypatch):
    from twin.clients.his import HISClient
    obs = [{"code": {"text": "Total Cholesterol"}, "valueQuantity": {"value": 210}},
           {"code": {"text": "HDL"}, "valueQuantity": {"value": 42}}]
    conds = [{"resourceType": "Condition", "code": {"text": "Pregnancy state (Z34.0)"}}]
    monkeypatch.setattr(HISClient, "fhir_read", lambda self, rt, pid: {
        "resourceType": "Patient", "id": "P1", "gender": "female", "birthDate": "1985-01-01"})
    monkeypatch.setattr(HISClient, "fhir_search", lambda self, rt, **kw: {"_rtype": rt})
    monkeypatch.setattr(HISClient, "bundle_resources",
                        lambda self, b: {"Observation": obs, "Condition": conds}.get(b.get("_rtype"), []))
    monkeypatch.setattr(HISClient, "twin_vitals", lambda self, pid: {"status": "error"})
    base = client.get("/api/v1/patients/P1/risk-projection",
                      headers=doctor_headers).json()["data"]["base"]
    assert base["applicability"]["pregnant"] is True
    assert base["ascvd10yrPct"] is None and "임신" in (base["note"] or "")


# ── CDS: None 지표는 카드 문자열에서 제외("ASCVD None%" HIS 발송 방지) ──
def test_cds_card_omits_none_metrics(client, monkeypatch):
    from twin.config import settings
    secret = "cds-secret-xyz"
    monkeypatch.setattr(settings, "twin_launch_secret", secret)
    from twin.clients.his import HISClient
    monkeypatch.setattr(HISClient, "fhir_read", lambda self, rt, pid: {"resourceType": "Patient", "id": pid})
    monkeypatch.setattr(HISClient, "fhir_search", lambda self, rt, **kw: {"entry": []})
    monkeypatch.setattr(HISClient, "bundle_resources", lambda self, b: [])
    from twin.routers import cds
    monkeypatch.setattr(cds, "_factors", lambda patient, obs: {})
    monkeypatch.setattr(cds.clinical, "project", lambda **kw: {
        "riskLevel": None, "ascvdCategory": None, "ascvd10yrPct": None,
        "ukpdsChd10yrPct": None, "egfr": None, "ckdStage": None, "riskIndex": None,
        "pediatric": False, "note": None, "disclaimer": "d"})
    sig = hmac.new(secret.encode(), b"cds-hooks", hashlib.sha256).hexdigest()
    r = client.post("/cds-services/twin-patient-view", json={"context": {"patientId": "p1"}},
                    headers={"Authorization": f"Bearer {sig}"})
    card = r.json()["cards"][0]
    assert "None" not in card["summary"] and "None" not in card["detail"]
