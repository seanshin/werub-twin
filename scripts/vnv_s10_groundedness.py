#!/usr/bin/env python3
"""V&V S10-3 근거 일치성(groundedness) 검증 하니스 (식약처 LLM 가이드라인 [표6-3]·[표7-1]).

**목적**: `evidence.cite()`가 반환하는 임상 근거의 **관련성**을 검증한다. AI 서버 벡터검색은
관련성 임계 없이 무관 키워드에도 근거를 반환하므로, 트윈이 `confidence`(코사인) 임계로 오인용을
차단하는지 실 AI 서버로 확인한다. 규칙 기반(LLM-judge 아님·p.22 준수).

    docker compose exec -T twin-api sh -c 'cp <이 파일> /app/x.py && cd /app && python x.py'

**검증 규칙(게이트)**:
  ① 관련 근거 확보  : 실 임상 키워드 → 근거 ≥1개(관련 주제는 근거가 있어야)
  ② 출처 무결       : 각 근거가 `title`(출처명)을 가짐(빈 껍데기 아님)
  ③ **무관 근거 0** : 무의미·비임상 입력 → 근거 **0개**(오인용 차단)

**③이 게이트가 된 경위(v1.20.60)**: 이전엔 트윈이 보장 불가였다 — `relevance`가 **RRF 순위 점수**
라 유사도 정보가 원리적으로 없어(AI 서버 S2 회신) 무작위 토큰도 1순위면 ~1.5를 받았고, 임계를
올리면 진짜 근거만 잃었다. AI 서버가 **`confidence`(0~1 코사인)** 를 신설하며 해소:
  - 실측: 임상 **0.503~0.715** vs 무의미 **0.402~0.474** → 임계 **0.49**로 완전 분리
  - 결과: 무관 입력 근거 3.0(필터 전) → 0.8(relevance 필터) → **0.0**(confidence 필터)

**실사용 방어(핵심)**: 트윈은 evidence를 `_clinical_summary`의 **진단 키워드**(Condition.code.text)
로만 호출한다. 임의 텍스트를 키워드로 넣는 경로가 없어 어휘 노이즈는 **실사용에서 미발생**.

**S10-3 범위(정직)**: narrative(주장)와 evidence(근거)는 **독립 생성**이라(RAG 아님) "주장↔근거
문장 일치"는 강제 대상이 아니다. `source`에는 **발행기관**이 채워진다(AI 서버 S1 수정). URL·DOI는 코퍼스 미보유 → 잔여.
"""
from __future__ import annotations

import sys

RELEVANT = ["제2형 당뇨병 관리", "만성콩팥병(CKD)", "심혈관 위험 관리(ASCVD)", "고혈압", "심부전"]
# 게이트: 무의미 토큰·비임상 어휘 — confidence 임계로 **전건 0개**여야 함(오인용 차단)
NOISE_PROBE = ["xyzzy무의미키워드123", "qwzxpk lmnrst", "automobile engine",
               "quantum blockchain protocol", "날씨 예보", "음악 감상"]


def run() -> int:
    from twin import evidence
    from twin.config import settings

    print("=== V&V S10-3 근거 일치성(groundedness) 검증 ===")
    print(f"관련성 임계: confidence ≥ {settings.evidence_min_confidence} (폴백 relevance ≥ {settings.evidence_min_relevance})\n")

    ok_relevant, ok_titles = True, True

    print("① 관련 임상 키워드 → 근거 확보 + 출처 무결 (게이트)")
    for kw in RELEVANT:
        out = evidence.cite([kw])
        has = len(out) >= 1
        titled = all(c.get("title") for c in out)
        ok_relevant &= has
        ok_titles &= titled
        print(f"    [{'✓' if has and titled else '✗'}] {kw}: 근거 {len(out)}개"
              f"{' · 무제목 有' if not titled else ''}")

    print("\n③ 무관 입력(무의미·비임상) → 근거 0개 (게이트)")
    ok_noise = True
    for kw in NOISE_PROBE:
        out = evidence.cite([kw])
        blocked = len(out) == 0
        ok_noise &= blocked
        print(f"    [{'✓' if blocked else '✗'}] {kw}: 근거 {len(out)}개"
              f"  {[c.get('title') for c in out] if out else ''}")

    all_pass = ok_relevant and ok_titles and ok_noise
    print("\n" + "=" * 40)
    print(f"게이트 — ① 관련 확보: {ok_relevant} · ② 출처 무결: {ok_titles} · ③ 무관 차단: {ok_noise}")
    print(f"종합: {'✅ S10-3 PASS' if all_pass else '❌ S10-3 FAIL'} "
          f"(confidence 임계 {settings.evidence_min_confidence} · 잔여: source url/doi = AI 서버 코퍼스)")
    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(run())
