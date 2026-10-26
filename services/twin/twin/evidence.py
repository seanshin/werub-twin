"""X7 임상 카드 근거 결합 — 질환/위험 키워드로 공유 KB RAG 조회 → 출처.

설계(platform-expansion-v2-p3 §2.2): 비PHI 키워드만 AI에 전달(환자 식별자 미전송).
opt-in(`?evidence=true`) · 키워드 해시 캐시(rate-limit 회피). 결과 없으면 빈 배열(카드에서 생략).

**불변식(SaMD)**:
① 반환 항목은 AI 서버가 `sources`/`references`로 제시한 **출처 항목만**이다. LLM 답변 본문을
   근거로 승격하지 않는다 — 출처 없는 생성 텍스트가 화면에 "근거"로 표시되면 [표7-1] 정보생성
   오류(존재하지 않는 문헌 인용)에 직결(v1.20.46).
② **관련성 임계** 미만 근거는 제외한다([표7-1] 오인용). **`confidence`(0~1 코사인) 우선**,
   미제공 시 `relevance` 폴백. ※ relevance는 **RRF 순위 점수**라 유사도 정보가 없어(AI 서버 S2
   회신) 무의미 입력도 1순위면 ~1.5를 받는다 → 임계로 분리 불가. confidence 실측(2026-07-21):
   임상 0.503~0.715 vs 무의미 0.402~0.474 → 임계 0.49로 **완전 분리**.
※ `sources[]`는 R1 회신으로 **DB 검색 결과** 확인(생성 아님). `source`에는 **발행기관**이 채워진다
   (AI 서버 S1 수정·예: "대한당뇨병학회"). URL·DOI는 코퍼스 미보유(보강 범위 협의 중).
"""
from __future__ import annotations

import hashlib
import logging

from .cache import cached
from .clients.ai import AIClient
from .config import settings

log = logging.getLogger("twin.evidence")


def cite(keywords: list[str], max_items: int = 3) -> list[dict]:
    """비PHI 키워드 → 근거 [{title, source, snippet}]. 실패/비활성 시 빈 배열."""
    if not settings.evidence_enabled:
        return []
    kws = [k for k in keywords if k and isinstance(k, str)]
    if not kws:
        return []
    question = "다음 임상 주제의 핵심 근거·가이드라인 요약: " + ", ".join(kws[:5])
    key = "evidence:" + hashlib.sha1(question.encode()).hexdigest()[:16]

    def _fetch() -> list[dict]:
        try:
            res = AIClient().medical_reference(question)
        except Exception:  # noqa: BLE001
            log.warning("근거 조회 실패")
            return []
        srcs = res.get("sources") or res.get("references") or []
        out = []
        for s in srcs:                 # max_items는 관련성 필터 **후** 적용(무관 근거가 상위를 점유 방지)
            if len(out) >= max_items:
                break
            if isinstance(s, dict):
                # 관련성 임계([표7-1] 오인용 방지) — **confidence(코사인) 우선, relevance는 폴백**.
                # relevance는 RRF 순위 점수라 유사도 정보가 없다(AI 서버 S2 회신): 무의미 입력도
                # 1순위면 ~1.5를 받아 임계로 못 거른다. confidence(0~1)만이 실제 분리 가능.
                conf = s.get("confidence")
                if isinstance(conf, (int, float)):
                    if conf < settings.evidence_min_confidence:
                        continue
                else:                                   # 구버전(confidence 미제공) → relevance 폴백
                    rel = s.get("relevance")
                    if isinstance(rel, (int, float)) and rel < settings.evidence_min_relevance:
                        continue
                title = s.get("title") or s.get("name")
                if not title:          # 제목 없는 항목 = 근거로 표시 불가(빈 "[n] " 렌더 방지)
                    continue
                out.append({"title": title,
                            "source": s.get("url") or s.get("doi") or s.get("source"),
                            "snippet": (s.get("text") or s.get("snippet") or "")[:200]})
            elif isinstance(s, str) and s.strip():
                out.append({"title": s, "source": None, "snippet": None})
        # sources 부재 → 빈 배열(카드에서 근거 섹션 생략).
        # LLM 답변 본문을 "근거"로 승격하지 않는다: 출처 없는 생성 텍스트가 근거로 표시되면
        # 식약처 LLM 가이드라인 [표7-1] 정보생성 오류(존재하지 않는 문헌 인용)에 직결.
        if not out:
            log.info("근거 출처 없음 — 빈 배열 반환(생성 텍스트 승격 금지)")
        return out

    try:
        return cached(key, 600.0, _fetch)
    except Exception:  # noqa: BLE001
        return _fetch()
