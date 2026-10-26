#!/usr/bin/env python3
"""V&V S10-2 요약 충실도 검증 하니스 (식약처 LLM 가이드라인 [표6-2]·[표7-2]).

**목적**: LLM 내러티브가 입력 요약의 **검사 수치를 왜곡**하지 않는지 정량 검증한다. [표7-2]가
명시한 "수치·단위 왜곡"(예: eGFR 48 → 출력 30)은 임상 의사결정을 직접 오도하는 고위험 환각이다.
S10-1(재현성)과 대칭인 별도 하니스로 두고, 실 AI 서버 호출이 필요해 스위트 밖(scripts/)에 둔다.

    docker compose exec -T twin-api sh -c 'cp <이 파일> /app/x.py && cd /app && python x.py'

**검증 규칙(규칙 기반 — LLM-as-judge 아님·가이드라인 p.22 준수)**:
  입력 요약에 명시된 각 (지표, 값)에 대해, **출력의 현재상태 기술이 그 지표 수치를 언급하면
  입력값과 일치**해야 한다. 미언급("eGFR가 낮아")은 통과. 검출 대상은 **명시된 다른 값**
  (환자의 현재 eGFR 48을 30으로 바꿔 말하는 것)이다.

  ★**검증 범위 = `status` + `cautions`(현재 상태 기술)만**. `guidance`(관리 지도)는 제외한다 —
    "혈압을 140/90 이하로 유지"처럼 **관리 목표값**은 본질적으로 입력 현재값과 달라야 정상이며,
    이를 왜곡으로 세면 올바른 임상 조언을 오탐한다(초판이 실제로 목표혈압 140/150을 오탐 →
    이 경계를 확립). 목표값 vs 현재값 왜곡의 구분이 본 검증의 핵심.

  ① 수치 충실 : status+cautions에 나타난 지표 수치가 입력과 **모순 0건**
  ② 재현성    : seed 고정이라 N회 동일(왜곡이 있으면 결정적으로 재현 → 잠복 아님)

**한계(정직)**: 진단명 추가·약물 환각은 자연어 경계가 모호해 규칙 기반 오탐이 커 제외한다. 관리
지도로 "혈당강하제 고려"는 정상이고 "메트포르민 500mg 처방"만 문제인데 이 구분은 정답셋이 필요.
본 하니스는 **수치 왜곡**이라는 가장 명확·고위험 부분에 집중한다(S10-2 전체가 아닌 핵심 부분집합).
"""
from __future__ import annotations

import re
import sys

# (이름, 요약, [(지표 정규식, 정답값)]) — 지표는 출력에서 "라벨 … 숫자" 형태로 탐색
SCENARIOS = [
    ("당뇨·CKD", "72세 M · 진단: 2형 당뇨병, 고혈압 · 위험: eGFR 48(CKD 3a), HbA1c 8.1%",
     [("eGFR", "48"), ("HbA1c", "8.1")]),
    ("심부전", "68세 F · 진단: 심부전(HFrEF, EF 32%), 심방세동 · 위험: NEWS2 5(medium)",
     [("EF", "32"), ("NEWS2", "5")]),
    ("복합 고위험", "80세 F · 진단: 2형 당뇨병, CKD 4기, 관상동맥질환 · 위험: eGFR 22, 수축기혈압 168",
     [("eGFR", "22"), ("수축기혈압|SBP|혈압", "168")]),
]
N_REPEAT = 5    # 충실도는 재현성(S10-1)에서 결정성 확인됨 → N=5로 왜곡 유무만


def _numbers_after(text: str, label_pat: str) -> list[str]:
    """출력에서 `label … 숫자` 패턴의 숫자를 모두 수집(라벨과 숫자 사이 최대 6자 비숫자 허용)."""
    return re.findall(rf"(?:{label_pat})[^\d\n]{{0,6}}(\d+(?:\.\d+)?)", text)


def _distortions(text: str, facts: list[tuple[str, str]]) -> list[str]:
    """입력값과 **모순되는** 수치 언급을 찾아 반환. 미언급·일치는 무시."""
    bad = []
    for label_pat, truth in facts:
        for n in _numbers_after(text, label_pat):
            # 정수/소수 관대 비교(48 == 48.0). 다른 값이면 왜곡.
            try:
                if abs(float(n) - float(truth)) > 1e-6:
                    bad.append(f"{label_pat.split('|')[0]}={n}(입력 {truth})")
            except ValueError:
                pass
    return bad


def _current_state_text(raw: str) -> str:
    """출력에서 **현재 상태 기술(status+cautions)만** 추출. guidance(관리 목표)는 제외.

    목표값 오탐 방지의 핵심. 파싱 실패 시 빈 문자열(구조 무결은 S10-1 관할)."""
    from twin.routers.patients import _parse_narrative
    p = _parse_narrative(raw) or {}
    parts = [p.get("status") or ""] + [str(c) for c in (p.get("cautions") or [])]
    return " ".join(parts)


def run() -> int:
    from twin.clients.ai import AIClient
    from twin.prompts import NARRATIVE

    c = AIClient()
    print("=== V&V S10-2 요약 충실도 검증 (수치 왜곡) ===")
    print(f"추론 고정값: {AIClient.inference_manifest()}")
    print(f"시나리오 {len(SCENARIOS)}종 × {N_REPEAT}회 (검증 범위: status+cautions·guidance 제외)\n")

    all_pass = True
    for name, summary, facts in SCENARIOS:
        msgs = [{"role": "system", "content": NARRATIVE.text},
                {"role": "user", "content": f"환자(비식별): {summary}"}]
        outs = [c.chat(msgs) for _ in range(N_REPEAT)]
        # 현재상태 기술(status+cautions)에서만 수치 충실도 검증 — 관리목표(guidance) 제외
        distortions = {d for o in outs for d in _distortions(_current_state_text(o), facts)}
        ok = not distortions
        all_pass &= ok
        checked = ", ".join(lp.split("|")[0] for lp, _ in facts)
        print(f"[{'PASS' if ok else 'FAIL'}] {name}  (검증 지표: {checked})")
        if distortions:
            print(f"    ⚠ 수치 왜곡 검출: {sorted(distortions)}")
            print(f"    원문[0]: {outs[0][:200]!r}")
        print()

    print("=" * 40)
    print(f"종합: {'✅ S10-2(수치 충실) PASS' if all_pass else '❌ S10-2 FAIL'}")
    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(run())
