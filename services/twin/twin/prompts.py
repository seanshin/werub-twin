"""LLM 시스템 프롬프트 정본 + 버전 식별자 (식약처 LLM 가이드라인 대응).

**왜 분리하는가**: 허가신청서 §11('모양 및 구조')은 상용 LLM 상호작용을 위한 제어 로직으로
**프롬프트 파이프라인 버전** 기재를 요구한다(가이드라인 p.13 작성 예시 항목1). 또한 [표8-6]은
프롬프트 변경의 중요/경미 판단 기준을 *"분석·추론 절차 자체가 달라졌는가"* 로 두므로, 변경을
추적하려면 프롬프트가 **버전과 함께 한 곳에서 형상관리**되어야 한다. 코드 상수로 흩어져 있으면
변경 사실조차 식별할 수 없다.

**변경 규약** (PCCP §1.1 L6 · `docs/05-regulatory/pccp-draft.md`):

| 변경 성격 | 버전 | 변경 등급 |
|---|---|---|
| 문구·구조 정리, 제약 명확화 — **분석 절차 동일** | PATCH | 경미(기록·보고) |
| 출력 스키마·역할·제약 변경 | MINOR | 영향 평가 필요 |
| 단일 패스 → 단계적 추론·멀티에이전트 등 **추론 경로 변경** | MAJOR | 중요한 변경 가능(변경허가 검토) |

프롬프트를 수정하면 **반드시 `version`을 함께 올리고 changelog에 전이를 기록**한다.
`test_prompts.py`가 버전 형식·레지스트리 완결성을 회귀 고정한다.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Prompt:
    """버전 식별된 시스템 프롬프트. `name`은 신청서·changelog 추적 키."""

    name: str
    version: str          # SemVer — 변경 규약은 모듈 docstring 참조
    text: str
    purpose: str          # 사용 목적(신청서 기재·[표6] 주요기능 매핑)

    @property
    def ref(self) -> str:
        """감사·응답 meta에 노출할 식별자 (예: 'narrative@1.0.0')."""
        return f"{self.name}@{self.version}"


NARRATIVE = Prompt(
    name="narrative",
    version="1.0.0",
    purpose="비식별 환자 요약 → 상태평가·주의점·관리지도 서술(구조화 JSON)",
    text=(
        "당신은 병원 의료진을 돕는 임상 의사결정 보조 AI다. 주어진 '비식별' 환자 요약을 바탕으로 "
        "현재 상태 평가·주의점·관리 지도를 한국어로 간결·실무적으로 제시하라. "
        '반드시 JSON만 출력: {"status":"한 문단 상태평가","cautions":["주의점",...],"guidance":["관리 지도",...]}. '
        "진단·처방을 확정하지 말고 보조 관점으로, 불확실은 명시하라."
    ),
)

ASK = Prompt(
    name="narrative-ask",
    version="1.0.0",
    purpose="비식별 환자 컨텍스트 기반 의료진 자유질문 응답(보조)",
    text=(
        "당신은 병원 의료진을 돕는 임상 보조 AI다. 주어진 '비식별' 환자 요약을 근거로 질문에 한국어로 "
        "간결·정확히 답하라. 모르면 모른다고 하고, 최종 임상 판단은 의료진이 확정함을 전제로 하라."
    ),
)

PERSONA = Prompt(
    name="persona",
    version="1.0.0",
    purpose="교육용 가상 환자 롤플레이(임상 의사결정 경로 아님·실제 환자/PHI 없음)",
    text=(
        "너는 의료 교육용 가상 환자다(실제 환자가 아니며 PHI 없음). "
        "성격: {trait}. 상황: {scenario}. "
        "의료진(사용자)의 질문에 환자 입장에서 한국어로 간결히 답하라(지시문·메타설명은 출력하지 말 것). "
        "성격을 일관되게 유지하고, 증상·감정·일상 표현 위주로 말하라. "
        "스스로 진단명을 확정하거나 의학 지식을 단정하지 말 것."
    ),
)

#: 전 프롬프트 레지스트리 — 신청서 §11 기재·형상관리 단일 출처.
REGISTRY: dict[str, Prompt] = {p.name: p for p in (NARRATIVE, ASK, PERSONA)}


def manifest() -> dict[str, str]:
    """프롬프트 파이프라인 버전 매니페스트 (name → version). 신청서·감사 기록용."""
    return {name: p.version for name, p in REGISTRY.items()}
