"""PREVENT base+UACR·full 모델(#8 계수 게이트 해제) — Khan 2023 supplement S12 재현 고정.

계수 = PooledCohort coefs_prevent.xlsx acr/full 시트 프로그램 추출(손전사 금지).
기대값 = PooledCohort testthat(공식 AHA 온라인 계산기 대조 스위트) 전사.
★ ASCVD·여성·SDI 결측 → 십분위 1 대입은 참조 구현/온라인 계산기 정합 동작(주석 참조).
"""
from twin.risk.clinical import project
from twin.risk.clinical_prevent import prevent_risk

# S12 표준 프로필: 50세 F/M · TC200/HDL45 · SBP160(치료) · 당뇨 · 비흡연 · BMI35 · eGFR90
_S12 = dict(total_chol=200, hdl=45, sbp=160, diabetes=True, smoker=False,
            bmi=35, egfr=90, treated_bp=True, statin=False, age=50)


def _fm(exp_f, exp_m, **kw):
    assert prevent_risk(sex="F", **kw) == exp_f
    assert prevent_risk(sex="M", **kw) == exp_m


def test_acr_model_s12_reproduction():
    """base+UACR(acr=40): 10년 ASCVD/총CVD/HF + 30년 ASCVD 전건 S12 정확 재현."""
    _fm(9.9, 11.0, acr=40, outcome="ascvd", horizon=10, **_S12)
    _fm(16.0, 17.2, acr=40, outcome="cvd", horizon=10, **_S12)
    _fm(8.9, 11.0, acr=40, outcome="hf", horizon=10, **_S12)
    _fm(36.3, 35.5, acr=40, outcome="ascvd", horizon=30, **_S12)


def test_full_model_s12_reproduction():
    """full(acr=40·hba1c=7.5·sdi=8): 10년 3결과 + 30년 ASCVD 정확 재현."""
    kw = dict(acr=40, hba1c=7.5, sdi=8, **_S12)
    _fm(9.6, 11.0, outcome="ascvd", horizon=10, **kw)
    _fm(15.6, 18.1, outcome="cvd", horizon=10, **kw)
    _fm(9.3, 12.1, outcome="hf", horizon=10, **kw)
    _fm(34.4, 33.8, outcome="ascvd", horizon=30, **kw)


def test_full_model_missing_sdi_korea_path():
    """SDI 결측(한국 상시 경로) — S12 결측 케이스 2건 재현(여성 십분위1 대입 포함)."""
    kw2 = dict(total_chol=231, hdl=46, sbp=150, diabetes=True, smoker=False,
               bmi=35, egfr=90, treated_bp=True, statin=False, age=56)
    _fm(7.7, 11.6, acr=900, hba1c=3, outcome="ascvd", horizon=10, **kw2)
    kw3 = dict(total_chol=200, hdl=46, sbp=169, diabetes=False, smoker=False,
               bmi=35, egfr=90, treated_bp=False, statin=False, age=50)
    _fm(2.6, 4.1, acr=40, hba1c=3, outcome="ascvd", horizon=10, **kw3)


def test_model_selection_and_guards():
    base = prevent_risk(sex="F", outcome="ascvd", horizon=10, **_S12)
    acr = prevent_risk(sex="F", acr=40, outcome="ascvd", horizon=10, **_S12)
    assert base == 9.2 and acr == 9.9 and acr != base   # acr 제공 → UACR 모델 실사용
    # 비양수 ACR(데이터 오류) → UACR 항 무시(base와 동일·log 정의역 보호)
    assert prevent_risk(sex="F", acr=0, outcome="ascvd", horizon=10, **_S12) == base
    assert prevent_risk(sex="F", acr=-5, outcome="ascvd", horizon=10, **_S12) == base
    # hba1c 단독은 기존 HbA1c 모델 유지(회귀 없음 — S12 .0835 → 1자리 반올림 8.3)
    assert prevent_risk(sex="F", hba1c=7.5, outcome="ascvd", horizon=10, **_S12) == 8.3


def test_project_wires_acr_and_labels_model():
    """project()가 ACR(#8 산출)을 PREVENT에 전달·모델 라벨 표기."""
    kw = dict(age=50, sex="F", creatinine=1.0, total_chol=200, hdl=45, sbp=160,
              treated_bp=True, diabetes=True, bmi=35.0)
    r = project(acr=40.0, **kw)
    assert r["preventModel"] == "PREVENT+UACR"
    r2 = project(acr=40.0, hba1c=7.5, **kw)
    assert r2["preventModel"] == "PREVENT-full"
    assert project(**kw)["preventModel"] == "PREVENT"
    # UACR 반영으로 위험 상향(신장 손상 신호) — 방향 sanity
    assert r["preventAscvd10yrPct"] > project(**kw)["preventAscvd10yrPct"]
