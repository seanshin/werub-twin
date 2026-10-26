"""V&V S10-1 재현성 하니스의 판정 로직 회귀 고정.

하니스 자체는 실 AI 호출이 필요해 스위트 밖(scripts/)이지만, **판정 함수(구조 무결·언어 안정)가
v1.20.51 결함을 실제로 잡고 정상 케이스는 통과시키는지**는 외부 의존 없이 검증할 수 있다.
이 판정이 조용히 무력화되면 하니스가 거짓 PASS를 낸다(규제 증거 신뢰성 훼손).
"""
import importlib.util
from pathlib import Path

import pytest

# tests/ → services/twin → services → repo-root(=parents[3]) / scripts
_SPEC = importlib.util.spec_from_file_location(
    "vnv_s10", Path(__file__).resolve().parents[3] / "scripts" / "vnv_s10_reproducibility.py")
vnv = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(vnv)


def test_valid_json_accepts_wellformed():
    """정상 내러티브(cautions 有) → 파싱 성공."""
    o = vnv._valid_json_narrative('{"status":"관리 필요","cautions":["신장 주의"],"guidance":["관찰"]}')
    assert o and o["status"] == "관리 필요" and len(o["cautions"]) == 1


def test_valid_json_accepts_empty_cautions_for_normal_patient():
    """정상 범위 환자 → cautions 빈 배열도 **유효**(임상적으로 옳음)."""
    o = vnv._valid_json_narrative('{"status":"정상 범위","cautions":[],"guidance":["지속 관찰"]}')
    assert o is not None and o["cautions"] == [] and len(o["guidance"]) == 1


def test_valid_json_rejects_v512_breakage():
    """v1.20.51 결함 재현 — 배열 미닫힘(cautions `]` 누락) → 파싱 실패로 포착.

    이것이 정상 환자의 정당한 빈 배열과 파손을 구분하는 핵심 판정이다.
    """
    broken = ('{"status":"관리 필요","cautions":["신장 주의","심혈관 위험 증가应注意患者的摘要'
              '：72岁男性","guidance":["密切监测"]}')
    assert vnv._valid_json_narrative(broken) is None


def test_valid_json_strips_code_fence():
    o = vnv._valid_json_narrative('```json\n{"status":"x","cautions":[],"guidance":["y"]}\n```')
    assert o and o["status"] == "x"


def test_has_chinese_detects_language_collapse():
    """언어 붕괴(중국어 혼입) 탐지 — v1.20.51 회귀 방지."""
    assert vnv._has_chinese("심혈관 위험 증가应注意") is True
    assert vnv._has_chinese("고혈압과 당뇨병 관리 필요") is False


@pytest.mark.parametrize("scn", vnv.SCENARIOS)
def test_scenarios_are_deidentified(scn):
    """검증 시나리오는 비식별(name/mrn 없음) — 하니스가 PHI를 AI에 보내지 않음."""
    import re
    name, summary = scn
    assert not re.search(r"\d{6}\s*-\s*\d{7}|\d{7,}", summary)   # 주민번호/MRN 패턴 부재
