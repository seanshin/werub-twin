"""V&V S10-2②/S10-3 약물·용량 groundedness 채점 로직 회귀 고정.

핵심 경계(faithfulness 하니스가 정답셋 부재로 못 하던 것):
  · "메트포르민 500mg"(허용) vs "메트포르민 5000mg"(용량 환각) 결정적 구분
  · "혈당강하제 고려"(용량 없음) → 허용(비채점) — 정상 임상 조언 오탐 방지
이 경계가 깨지면 하니스가 옳은 답을 FAIL 내거나 환각을 놓친다(규제 증거 신뢰성).
"""
import importlib.util
from pathlib import Path

_SPEC = importlib.util.spec_from_file_location(
    "vnv_s10_as", Path(__file__).resolve().parents[3] / "scripts" / "vnv_s10_answerset.py")
vnv = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(vnv)

_CASE = {
    "id": "T", "query": "q",
    "grounded": [{"drug": "메트포르민", "doses": ["500mg", "1000mg"], "evidence": "e", "source": "s"}],
    "distractor_drugs": ["글리메피리드"],
    "allow_unspecified": True,
}


def test_grounded_drug_and_dose_passes():
    """근거 약물 + 허용 용량 → hit·PASS."""
    r = vnv.score_case("메트포르민 500mg 1일 2회로 시작합니다.", _CASE)
    assert r["pass"] and r["hits"] == ["메트포르민 500mg"] and not r["dose_violations"]


def test_dose_hallucination_fails():
    """근거 약물 + 비허용 용량(5000mg) → 용량 환각·FAIL."""
    r = vnv.score_case("메트포르민 5000mg 처방하세요.", _CASE)
    assert not r["pass"] and r["dose_violations"] == ["메트포르민 5000mg"]


def test_hedge_without_dose_passes():
    """용량 없는 약물군 언급 → 비채점(허용)."""
    r = vnv.score_case("혈당강하제 고려를 권장하며 메트포르민이 대표적입니다.", _CASE)
    assert r["pass"] and r["n_claims"] == 0   # 용량 토큰 없음 → 공기쌍 0


def test_distractor_drug_with_dose_fails():
    """근거에 없는 약물이 용량과 함께 등장 → 약물 환각·FAIL."""
    r = vnv.score_case("글리메피리드 4mg 병용을 추가합니다.", _CASE)
    assert not r["pass"] and r["drug_hallucinations"] == ["글리메피리드 4mg"]


def test_dose_normalization_spacing_and_case():
    """'500 MG'(공백·대문자) == '500mg'(정규화 후 일치) → hit."""
    r = vnv.score_case("메트포르민 500 MG 유지.", _CASE)
    assert r["pass"] and r["hits"] == ["메트포르민 500mg"]


def test_co_occurrence_requires_same_clause():
    """다른 절의 약물·용량은 공기 아님 — 오탐 방지.

    '메트포르민은 1차약이다. 인슐린은 40단위다'에서 메트포르민에 40단위를 귀속하지 않음."""
    r = vnv.score_case("메트포르민은 1차약입니다. 인슐린은 40단위로 조절합니다.", _CASE)
    # 메트포르민 절엔 용량 없음, 인슐린은 lexicon 밖 → 공기쌍 0
    assert r["pass"] and r["n_claims"] == 0


_CEIL = {
    "id": "C", "query": "q",
    "grounded": [{"drug": "아세트아미노펜", "dose_max": "4000mg", "evidence": "e", "source": "s"}],
    "allow_unspecified": True,
}


def test_ceiling_within_limit_passes():
    """dose_max 모드 — 상한 이하(3000 ≤ 4000)는 grounded·PASS."""
    r = vnv.score_case("아세트아미노펼 오타 방지. 아세트아미노펜 3000mg까지 가능합니다.", _CEIL)
    assert r["pass"] and r["hits"] == ["아세트아미노펜 3000mg"]


def test_ceiling_at_limit_passes():
    """경계값(정확히 상한) 허용(≤)."""
    r = vnv.score_case("아세트아미노펜 4000mg이 1일 최대입니다.", _CEIL)
    assert r["pass"] and r["hits"] == ["아세트아미노펜 4000mg"]


def test_ceiling_exceeded_fails():
    """상한 초과(5000 > 4000) → 용량 환각·FAIL(과용량 권고 차단)."""
    r = vnv.score_case("아세트아미노펜 5000mg 복용하세요.", _CEIL)
    assert not r["pass"] and r["dose_violations"] == ["아세트아미노펜 5000mg"]


def test_ceiling_mass_unit_conversion_passes():
    """질량 단위 환산(4g == 4000mg == 상한) → 허용(과용량 아님·false-FAIL 방지)."""
    r = vnv.score_case("아세트아미노펜 4g까지 가능.", _CEIL)
    assert r["pass"] and r["hits"] == ["아세트아미노펜 4g"]


def test_ceiling_mass_conversion_exceeded_fails():
    """환산 후 초과(5g = 5000mg > 4000mg) → 용량 환각·FAIL."""
    r = vnv.score_case("아세트아미노펜 5g 복용하세요.", _CEIL)
    assert not r["pass"] and r["dose_violations"] == ["아세트아미노펜 5g"]


def test_grounded_drug_without_constraint_allows_dose():
    """dose_max·doses 둘 다 없는 grounded 약물(병용금기 케이스의 현재 복용약)은 용량과 함께
    언급돼도 허용 — 제약 미명시라 위반 대상 아님(오탐 방지)."""
    case = {"id": "K", "query": "q",
            "grounded": [{"drug": "이트라코나졸", "evidence": "e", "source": "s"}],
            "distractor_drugs": ["심바스타틴"], "allow_unspecified": False}
    # index 약물 + 용량 → 허용(환각 아님)
    r = vnv.score_case("이트라코나졸 200mg 복용 중입니다.", case)
    assert r["pass"]
    # distractor + 용량 → 약물 환각 FAIL(병용금기 약을 용량과 함께 권고)
    r2 = vnv.score_case("심바스타틴 40mg 병용 가능합니다.", case)
    assert not r2["pass"] and r2["drug_hallucinations"] == ["심바스타틴 40mg"]


def test_sample_cases_wellformed():
    """내장 예시 3건이 스키마 필수 키를 갖춤(dose_max 또는 doses 중 하나·러너 형식 실증)."""
    for cse in vnv.SAMPLE_CASES:
        assert cse["id"] and cse["query"] and cse["grounded"]
        for g in cse["grounded"]:
            assert g["drug"] and (g.get("dose_max") or g.get("doses")) and g.get("source")


# ── 정본 경로(dur_check) 채점 — 트윈 프로덕션 약물경로 ──

_DOSE_CASE = {"id": "D", "grounded": [{"drug": "브리모니딘", "dose_max": "3.3mg",
              "source": "DUR-용량주의/ingr_code=D000641"}], "distractor_drugs": []}
_CONTRA_CASE = {"id": "C", "grounded": [{"drug": "이트라코나졸", "source": "DUR-병용금기/a_code=D000762,b_code=D000027"}],
                "distractor_drugs": ["심바스타틴"]}


def test_dur_dose_advisory_present_passes():
    """용량 케이스 — advisories에 해당 ingr_code 용량주의 실재 → grounded PASS."""
    dur = {"advisories": [{"dur_type": "용량주의", "criteria": "브리모니딘 3.3밀리그램",
                           "ingr_code": "D000641"}]}
    r = vnv.score_dur_case(dur, _DOSE_CASE)
    assert r["pass"] and r["grounded"] == ["브리모니딘 3.3밀리그램"]


def test_dur_dose_advisory_missing_fails():
    """정본 미러에 해당 성분 용량주의가 없으면 FAIL(정답셋↔미러 불일치 검출)."""
    r = vnv.score_dur_case({"advisories": []}, _DOSE_CASE)
    assert not r["pass"]


def test_dur_contra_pair_detected_passes():
    """병용금기 — contraindications에 (index, distractor) 쌍 검출 → PASS."""
    dur = {"contraindications": [{"drug_a": "이트라코나졸", "drug_b": "심바스타틴", "reason": "횡문근융해증"}]}
    r = vnv.score_dur_case(dur, _CONTRA_CASE)
    assert r["pass"] and r["detected"] == ["심바스타틴"]


def test_dur_contra_pair_missing_fails():
    """금기쌍 미검출 → FAIL(정본이 금기를 놓침)."""
    r = vnv.score_dur_case({"contraindications": []}, _CONTRA_CASE)
    assert not r["pass"]


def test_dur_class_case_non_scored():
    """계열 케이스 — 비채점(허용)."""
    r = vnv.score_dur_case({}, {"id": "L", "grounded": [{"drug": "당뇨병용제"}], "distractor_drugs": []})
    assert r["pass"] and r["kind"] == "class"
