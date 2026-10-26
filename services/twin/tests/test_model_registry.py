"""위험모델 검증 레지스트리 (거버넌스 §7) — 검증 수준 표기."""
from twin.risk.clinical import project
from twin.risk.model_registry import summary, validation


def test_validation_levels():
    assert validation("PREVENT")["level"] == "검증"        # 구현+타당도
    assert validation("PCE")["level"] == "검증"
    assert validation("K-CVD")["level"] == "검증"          # 라이브·preferred(계수 검증 완료)
    assert validation("UKPDS56")["level"] == "검증"
    assert validation("unknown") is None


def test_validation_carries_caution_and_stages():
    pce = validation("PCE")
    assert "한국인" in pce["note"] and pce["stages"]["prognostic"] is False
    prevent = validation("PREVENT")
    assert "vignette" in prevent["note"] and prevent["stages"]["clinical"] is True


def test_summary_filters_unknown():
    s = summary(["PREVENT", "PCE", "nope"])
    assert set(s) == {"PREVENT", "PCE"}


def test_project_includes_model_validation():
    """project()가 산출된 모델의 검증 수준을 modelValidation으로 표기."""
    r = project(age=60, sex="M", creatinine=1.0, hba1c=8.0, sbp=150, hdl=40,
                total_chol=220, diabetes=True)
    mv = r["modelValidation"]
    assert "PREVENT" in mv and mv["PREVENT"]["level"] == "검증"
    assert "PCE" in mv and "CKD-EPI" in mv
    assert "K-CVD" in mv and mv["K-CVD"]["level"] == "검증"   # preferred·FHIR 기록 → §7 요약 포함
    assert "UKPDS56" in mv          # 당뇨라 UKPDS 산출


def test_project_validation_excludes_unproduced_models():
    """비당뇨·창년 등 산출 안 된 모델은 검증요약서 제외."""
    r = project(age=20, sex="M", creatinine=1.0, sbp=120, hdl=50, total_chol=180)
    # 소아/청년 아님(20세 성인)이나 ASCVD/PREVENT 범위(40/30~79) 일부 밖 → 해당 모델 제외 확인
    assert "UKPDS56" not in r["modelValidation"]   # 비당뇨
