"""B2 오염 방지 매칭 경계 고정(enhancement-plan §B2) — 근연 분석물질 오염 클래스 직접 단위 회귀.

엔드포인트 테스트(AKI 요Cr 무시 등)가 행동을 덮지만, 오염 클래스 자체를 헬퍼 단위로 고정해
새 분석물질 추가 시(v1.20.15 교훈: 새 검사 추가 = 오염 클래스 재확인) 회귀를 조기 검출한다.
"""
from twin.routers.patients import _name_matches, _obs_value, _serum_cr_obs


def _obs(text, value=1.0):
    return {"code": {"text": text}, "valueQuantity": {"value": value}}


def test_word_boundary_analytes():
    """단어경계 클래스: HDL↔VLDL/비-HDL · AST↔gastrin · TG↔TgAb · ALT↔blast · BUN 부분매칭 차단."""
    assert _name_matches("HDL Cholesterol", "hdl")
    assert not _name_matches("VLDL Cholesterol", "hdl")
    assert not _name_matches("Non-HDL Cholesterol", "hdl")
    assert _name_matches("AST (SGOT)", "ast")
    assert not _name_matches("Gastrin", "ast")
    assert _name_matches("TG (Triglyceride)", "tg")
    assert not _name_matches("TgAb (Thyroglobulin Ab)", "tg")
    assert _name_matches("ALT (SGPT)", "alt")
    assert not _name_matches("Blast count", "alt")
    assert _name_matches("BUN", "bun")


def test_exclude_map_classes():
    """배제 맵: 총빌리루빈만(직접/간접 제외) · 혈청 Na/알부민만(요·ACR 제외) · 마이크로알부민 비 제외."""
    assert _name_matches("Total Bilirubin", "bilirubin")
    assert not _name_matches("Direct Bilirubin", "bilirubin")
    assert not _name_matches("Indirect (unconjugated) bilirubin", "bilirubin")
    assert _name_matches("Sodium", "sodium")
    assert not _name_matches("Urine Sodium", "sodium")
    assert _name_matches("Albumin", "albumin")
    assert not _name_matches("Microalbumin", "albumin")
    assert not _name_matches("Albumin/Creatinine ratio", "albumin")
    assert not _name_matches("Microalbumin/Creatinine ratio", "microalbumin")


def test_obs_value_picks_uncontaminated_first():
    """_obs_value: 오염 후보(VLDL·직접빌리루빈·요Na)를 건너뛰고 정상 분석물질 값 선택."""
    obs = [_obs("VLDL Cholesterol", 30), _obs("HDL Cholesterol", 52)]
    assert _obs_value(obs, "hdl") == 52
    obs2 = [_obs("Direct Bilirubin", 0.4), _obs("Total Bilirubin", 2.1)]
    assert _obs_value(obs2, "bilirubin") == 2.1
    obs3 = [_obs("Urine Sodium", 80), _obs("Sodium", 135)]
    assert _obs_value(obs3, "sodium") == 135


def test_serum_creatinine_filter():
    """혈청 Cr만 — 요Cr·ACR·청소율 오염 배제(eGFR/AKI/MELD 공용 경로)."""
    obs = [_obs("Urine Creatinine", 120), _obs("Creatinine Clearance", 95),
           _obs("Albumin/Creatinine Ratio", 25), _obs("Creatinine", 1.2)]
    kept = _serum_cr_obs(obs)
    assert [o["code"]["text"] for o in kept] == ["Creatinine"]
