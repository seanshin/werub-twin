#!/usr/bin/env python3
"""V&V S10-1 재현성 검증 하니스 (식약처 LLM 가이드라인 [표6-1] 재현성 · [표7-7] 비결정성).

**목적**: LLM 내러티브 경로의 재현성을 사전정의 합격기준으로 정량 검증하고, 그 결과를
**재현 가능한 V&V 증거**로 산출한다. 실 AI 서버 호출이 필요하므로 단위 테스트 스위트(외부
의존 0 원칙)가 아닌 **별도 검증 도구**로 둔다. 프로덕션 컨테이너에서 실행:

    docker compose exec -T twin-api python scripts/vnv_s10_reproducibility.py

**합격기준**(모든 시나리오·전 항목 충족 시 PASS):
  ① 재현성      : 동일 입력 N회 반복 → **완전 동일 출력**(seed 고정 결정성. 의미 유사도보다 강함)
  ② 구조 무결   : **원문이 유효한 JSON**(`json.loads` 성공) + `status` 비어있지 않음 + `guidance`≥1
                  ─ v1.20.51 결함(temp=0 시 JSON 배열 미닫힘 → cautions 유실)을 **원문 파싱**으로 포착.
                  ─ `cautions` 빈 배열은 **허용**: 정상 범위 환자에겐 주의점이 없는 게 임상적으로 옳다
                    (하니스 초판이 이를 오탐 → 임상 현실에 맞게 정련. 파손된 빈 것과 정당한 빈 것을
                     원문 JSON 유효성으로 구분).
  ③ 언어 안정성 : 출력에 **중국어(CJK 한자) 혼입 0** — v1.20.51 한국어→중국어 붕괴 회귀 방지

seed 고정(`settings.ai_chat_seed`)이라 **언제 실행해도 동일 결과** → V&V 증거의 재현성 자체가 보장.
※ **각 시나리오 측정 전 워밍업 1회를 버린다** — KV/프리픽스 캐시가 콜드면 첫 호출만 달라져 비결정으로
   오판된다(v1.20.62 롤백의 실제 원인·AI 서버 조사로 규명).
값(temperature·seed·model)을 바꾸면 재실측이 필요하며, 그 변경은 PCCP §1.1 L5/L1 판단 대상.
"""
from __future__ import annotations

import json
import sys

# 검증 시나리오 — 임상 도메인 다양성(대사/신장·심부전·정상 대조·복합). 특정 케이스 편중 방지.
SCENARIOS = [
    ("당뇨·CKD", "72세 M · 진단: 2형 당뇨병, 고혈압 · 위험: eGFR 48(CKD 3a), HbA1c 8.1%"),
    ("심부전", "68세 F · 진단: 심부전(HFrEF, EF 32%), 심방세동 · 위험: NEWS2 5(medium)"),
    ("정상 대조", "45세 M · 진단: 없음 · 위험: 정상 범위(BP 118/76, eGFR 95)"),
    ("복합 고위험", "80세 F · 진단: 2형 당뇨병, CKD 4기, 관상동맥질환 · 위험: eGFR 22, ASCVD 고위험"),
]
N_REPEAT = 10        # [표6-1] 재현성 N≥10


def _has_chinese(text: str) -> bool:
    """CJK 통합 한자(중국어) 포함 여부 — 한국어 서술엔 없어야 함."""
    return any("一" <= ch <= "鿿" for ch in text)


def _valid_json_narrative(text: str) -> dict | None:
    """원문에서 균형 중괄호 객체를 추출해 **엄격 파싱**(json.loads). 파손 시 None.

    `_parse_narrative`(런타임)는 파손 JSON도 status만 관대 추출하지만, V&V는 **원문이 온전한
    JSON인지**를 봐야 v1.20.51 배열 미닫힘 결함을 잡는다."""
    s = text.strip()
    if s.startswith("```"):
        import re
        s = re.sub(r"^```[a-zA-Z]*\n?", "", s)
        s = re.sub(r"\n?```\s*$", "", s).strip()
    start, end = s.find("{"), s.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        obj = json.loads(s[start:end + 1])
    except (ValueError, TypeError):
        return None
    return obj if isinstance(obj, dict) else None


def run() -> int:
    from twin.clients.ai import AIClient
    from twin.config import settings
    from twin.prompts import NARRATIVE

    c = AIClient()
    print("=== V&V S10-1 재현성 검증 ===")
    print(f"추론 고정값: {AIClient.inference_manifest()}")
    print(f"시나리오 {len(SCENARIOS)}종 × {N_REPEAT}회 = {len(SCENARIOS) * N_REPEAT} 호출\n")

    all_pass = True
    for name, summary in SCENARIOS:
        msgs = [{"role": "system", "content": NARRATIVE.text},
                {"role": "user", "content": f"환자(비식별): {summary}"}]
        c.chat(msgs)                   # 워밍업 1회(버림) — KV/프리픽스 캐시 콜드 혼입 차단
        outs = [c.chat(msgs) for _ in range(N_REPEAT)]

        reproducible = len(set(outs)) == 1
        parsed = [_valid_json_narrative(o) for o in outs]
        # 구조 무결: 원문 유효 JSON + status 존재 + guidance≥1 (cautions 빈 것은 정상 환자에 허용)
        schema_ok = all(
            p is not None and isinstance(p.get("status"), str) and p.get("status")
            and isinstance(p.get("cautions"), list) and isinstance(p.get("guidance"), list)
            and len(p["guidance"]) >= 1
            for p in parsed)
        lang_ok = not any(_has_chinese(o) for o in outs)

        ok = reproducible and schema_ok and lang_ok
        all_pass &= ok
        p0 = parsed[0] or {}
        print(f"[{'PASS' if ok else 'FAIL'}] {name}")
        print(f"    ① 재현성(N={N_REPEAT} 동일): {reproducible} (고유 출력 {len(set(outs))}개)")
        print(f"    ② 구조 무결(원문 유효 JSON·status·guidance≥1): {schema_ok} "
              f"(cautions {len(p0.get('cautions') or [])}·guidance {len(p0.get('guidance') or [])})")
        print(f"    ③ 언어 안정(중국어 0): {lang_ok}")
        if not ok:
            print(f"    ⚠ 원문[0]: {outs[0][:220]!r}")
        print()

    print("=" * 40)
    print(f"종합: {'✅ S10-1 PASS' if all_pass else '❌ S10-1 FAIL'} "
          f"(seed={settings.ai_chat_seed}·temp={settings.ai_chat_temperature} 고정 — 재실행 시 동일 결과)")
    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(run())
