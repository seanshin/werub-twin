"""시스템 프롬프트 버전 형상관리 회귀 고정 (식약처 LLM 가이드라인 §11·[표8-6]).

신청서 §11은 프롬프트 파이프라인 **버전** 기재를 요구하고, [표8-6]은 프롬프트 변경의
중요/경미 판단을 요구한다. 프롬프트가 버전 없이 코드에 흩어지면 변경 사실조차 식별할 수
없으므로, 아래 테스트가 ①레지스트리 완결성 ②버전 형식 ③라우터가 정본을 사용하는지를 고정한다.
"""
import re

import pytest

SEMVER = re.compile(r"^\d+\.\d+\.\d+$")


def test_registry_complete_and_versioned():
    """전 프롬프트가 레지스트리에 등재되고 SemVer 버전을 가진다."""
    from twin import prompts
    assert set(prompts.REGISTRY) == {"narrative", "narrative-ask", "persona"}
    for name, p in prompts.REGISTRY.items():
        assert p.name == name                    # 키↔name 일치(매니페스트 신뢰성)
        assert SEMVER.match(p.version), f"{name} 버전이 SemVer 아님: {p.version}"
        assert p.text.strip(), f"{name} 프롬프트 본문 비어 있음"
        assert p.purpose.strip(), f"{name} 사용목적 미기재(신청서 §11 기재 항목)"
        assert p.ref == f"{name}@{p.version}"


def test_manifest_matches_registry():
    """매니페스트(신청서·감사 기록용)가 레지스트리와 일치."""
    from twin import prompts
    assert prompts.manifest() == {n: p.version for n, p in prompts.REGISTRY.items()}


def test_prompts_are_immutable():
    """프롬프트는 frozen — 런타임 변조 시 버전이 실제와 어긋나는 것을 차단."""
    from twin import prompts
    with pytest.raises(Exception):
        prompts.NARRATIVE.version = "9.9.9"      # type: ignore[misc]


def test_routers_use_canonical_prompts():
    """라우터가 정본 프롬프트를 참조한다(인라인 문자열 재도입 방지)."""
    from twin import prompts
    from twin.routers import patients
    assert patients._NARRATIVE_PROMPT is prompts.NARRATIVE
    assert patients._ASK_PROMPT is prompts.ASK


def test_narrative_prompt_enforces_json_schema():
    """내러티브 프롬프트는 구조화 출력을 강제한다([표7-2] 위험통제 — 자유양식 금지).

    이 계약이 깨지면 `_parse_narrative`의 스키마 파싱이 무력화되므로 버전 상향 필수.
    """
    from twin import prompts
    text = prompts.NARRATIVE.text
    assert "JSON만 출력" in text
    for key in ("status", "cautions", "guidance"):
        assert f'"{key}"' in text


def test_persona_prompt_is_education_scoped():
    """persona는 교육용·비임상 스코프를 명시한다([FMEA F25] 통제 근거)."""
    from twin import prompts
    text = prompts.PERSONA.text
    assert "교육용" in text and "PHI 없음" in text
    assert "{trait}" in text and "{scenario}" in text     # 포맷 자리표시자 보존
