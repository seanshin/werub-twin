"""#8 ACR + KDIGO CKD 위험범주 사전배선 — 요크레아티닌 노출 시 자동 결선.

※ PREVENT full-model UACR 위험은 계수 게이트(미전사)라 범위 밖. 본 작업은 ACR 산출·KDIGO staging.
"""
from twin.risk.clinical import (
    acr_mg_g, albuminuria_stage, kdigo_ckd_risk, project,
)
from twin.routers.patients import _factors


def test_acr_computation():
    assert acr_mg_g(30, 100) == 30.0      # 30 mg/L × 100 / 100 mg/dL = 30 mg/g
    assert acr_mg_g(50, 50) == 100.0
    assert acr_mg_g(None, 100) is None
    assert acr_mg_g(30, 0) is None        # 0 크레아티닌 → None(보호)
    assert acr_mg_g(30, None) is None


def test_albuminuria_stage():
    assert albuminuria_stage(10) == "A1"
    assert albuminuria_stage(30) == "A2"
    assert albuminuria_stage(300) == "A2"
    assert albuminuria_stage(301) == "A3"
    assert albuminuria_stage(None) is None


def test_kdigo_heatmap():
    assert kdigo_ckd_risk(95, "A1") == "low"          # G1×A1
    assert kdigo_ckd_risk(70, "A2") == "moderate"     # G2×A2
    assert kdigo_ckd_risk(50, "A2") == "high"         # G3a×A2
    assert kdigo_ckd_risk(50, "A3") == "very-high"    # G3a×A3
    assert kdigo_ckd_risk(40, "A1") == "high"         # G3b×A1
    assert kdigo_ckd_risk(20, "A1") == "very-high"    # G4×A1
    assert kdigo_ckd_risk(None, "A1") is None
    assert kdigo_ckd_risk(50, None) is None


def _obs(text, value):
    return {"code": {"text": text}, "valueQuantity": {"value": value}}


def test_factors_computes_acr_from_components():
    patient = {"birthDate": "1965-01-01", "gender": "male"}
    obs = [_obs("Microalbumin", 50), _obs("Creatinine, urine", 50)]  # mg/L, mg/dL → 100 mg/g
    f = _factors(patient, obs)
    assert f["acr"] == 100.0


def test_factors_prefers_direct_acr():
    patient = {"birthDate": "1965-01-01", "gender": "female"}
    obs = [_obs("Albumin/Creatinine ratio", 250), _obs("Microalbumin", 50), _obs("Creatinine, urine", 50)]
    f = _factors(patient, obs)
    assert f["acr"] == 250          # 직접 ACR 우선


def test_factors_acr_none_when_absent():
    f = _factors({"birthDate": "1965-01-01", "gender": "male"}, [_obs("HbA1c", 6.0)])
    assert f["acr"] is None         # 부재 → None(현행 유지)


def test_project_surfaces_kdigo():
    # eGFR ~G3a(크레아티닌 높임) + ACR A3 → very-high
    out = project(age=70, sex="M", creatinine=1.6, acr=400)
    assert out["acr"] == 400
    assert out["albuminuriaStage"] == "A3"
    assert out["kdigoCkdRisk"] in ("high", "very-high")
    # ACR 부재 → None(현행)
    out2 = project(age=70, sex="M", creatinine=1.0)
    assert out2["acr"] is None and out2["albuminuriaStage"] is None and out2["kdigoCkdRisk"] is None
