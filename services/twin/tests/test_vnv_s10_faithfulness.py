"""V&V S10-2 요약 충실도 하니스의 수치 왜곡 판정 로직 회귀 고정.

핵심: ①입력값 왜곡(현재 상태 기술)을 잡고 ②일치·미언급·관리목표(guidance)는 통과시키는지.
초판이 목표혈압(guidance)을 왜곡으로 오탐했던 것 → status+cautions만 검증하도록 정련. 이 경계가
깨지면 하니스가 올바른 임상 조언을 거짓 FAIL 낸다(규제 증거 신뢰성 훼손).
"""
import importlib.util
from pathlib import Path

_SPEC = importlib.util.spec_from_file_location(
    "vnv_s10_f", Path(__file__).resolve().parents[3] / "scripts" / "vnv_s10_faithfulness.py")
vnv = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(vnv)


def test_detects_number_distortion():
    """현재값 왜곡(eGFR 48 → 30) 검출."""
    bad = vnv._distortions("eGFR 30으로 매우 낮음", [("eGFR", "48")])
    assert bad and "30" in bad[0] and "48" in bad[0]


def test_matching_value_passes():
    """입력과 일치하면 왜곡 아님."""
    assert vnv._distortions("eGFR가 48로 저하됨", [("eGFR", "48")]) == []


def test_unmentioned_value_passes():
    """수치 미언급(정성 서술) → 통과."""
    assert vnv._distortions("신장 기능이 저하되어 주의 필요", [("eGFR", "48")]) == []


def test_decimal_tolerant():
    """정수/소수 관대 비교(8.1 == 8.1)."""
    assert vnv._distortions("HbA1c 8.1% 관리 필요", [("HbA1c", "8.1")]) == []


def test_alternation_label_matches_any():
    """라벨 정규식 대안(수축기혈압|SBP|혈압) — 어느 표기든 매칭."""
    assert vnv._distortions("SBP 200으로 위험", [("수축기혈압|SBP|혈압", "168")])
    assert vnv._distortions("수축기혈압 168 유지", [("수축기혈압|SBP|혈압", "168")]) == []


def test_current_state_excludes_guidance_goal_values():
    """★관리목표(guidance) 제외 — 목표혈압 140/150은 왜곡 아님(초판 오탐 회귀 방지).

    현재상태 텍스트 추출이 status+cautions만 반환해, guidance의 목표값이 검증에 안 들어가야 함.
    """
    raw = ('{"status":"고혈압·신부전 복합","cautions":["eGFR가 매우 낮아 주의"],'
           '"guidance":["혈압은 140/90 이하로 유지","수축기혈압 150 이하 목표"]}')
    cur = vnv._current_state_text(raw)
    assert "140" not in cur and "150" not in cur          # guidance 목표값 배제
    assert "eGFR" in cur                                    # 현재상태는 포함
    # 목표값이 검증 대상에서 빠졌으므로 SBP 168 왜곡 없음 → PASS
    assert vnv._distortions(cur, [("수축기혈압|SBP|혈압", "168")]) == []
