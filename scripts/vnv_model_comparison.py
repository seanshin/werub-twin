#!/usr/bin/env python3
"""모델 교체 성능 동등성 비교 (PCCP §1.1 **L1** 판단 근거).

**목적**: LLM 모델 교체 시 [표8-1]의 경미 판정 조건인 *"핵심 임상 성능이 허가 범위 내임을 확인"*
을 실측으로 판단한다. 현행 고정 모델과 후보 모델을 **동일 조건**(프롬프트·파라미터·seed)에서
나란히 돌려 S10-1(재현성)·S10-2(수치 충실도) 기준과 실용 지표(지연·출력 풍부도)를 비교한다.

    docker compose exec -T twin-api sh -c 'cp <이 파일> /app/x.py && cd /app && python x.py'

**⚠️ 캐시 상태 통제(v1.20.62 오판의 실제 원인)**: 14b를 "재현성 OK"로 판정해 전환했다가 롤백했는데,
원인은 **표본 수가 아니라 KV/프리픽스 캐시 콜드/웜 상태**였다(AI 서버 조사: 순차 8회 중 **첫 호출만
다르고 이후 7회 동일**). 콜드에서 시작하면 첫 결과가 섞여 비결정으로 보인다.
→ **각 모델 측정 전 워밍업 1회를 버린다**(아래 `_warmup`). N 상향은 보조 수단일 뿐 해법이 아니다.

**판정 기준**(후보 모델이 전건 충족해야 '경미' 후보):
  ① 재현성    : seed 고정 N회 → 완전 동일 출력
  ② 구조 무결 : 원문 유효 JSON · `status` 존재 · `guidance`≥1
  ③ 언어 안정 : 중국어(CJK 한자) 혼입 0
  ④ 수치 충실 : 현재상태 기술(status+cautions)의 입력 수치 왜곡 0
  ⑤ 실용성    : 응답 지연이 임상 화면에서 수용 가능한 범위

**주의**: 본 비교는 *기술적 동등성*만 본다. 실제 교체 결정은 임상 유용성·비용·운영 부하를 함께
고려해야 하며, 교체 시 `ai_chat_model`·`ai_chat_model_digest`를 함께 갱신하고 changelog에
[표8-1] 판단 근거로 기록한다.
"""
from __future__ import annotations

import json
import re
import sys
import time

CANDIDATES = ["qwen2.5:7b", "qwen2.5:14b"]      # [현행, 후보]
N_REPEAT = 10        # ⚠️ N=5는 비결정성 검출 불충분(v1.20.62 오판 원인) — S10-1과 동일 N≥10 필수

CASES = [
    ("당뇨·CKD", "72세 M · 진단: 2형 당뇨병, 고혈압 · 위험: eGFR 48(CKD 3a), HbA1c 8.1%",
     [("eGFR", "48"), ("HbA1c", "8.1")]),
    ("심부전", "68세 F · 진단: 심부전(HFrEF, EF 32%), 심방세동 · 위험: NEWS2 5(medium)",
     [("EF", "32"), ("NEWS2", "5")]),
    ("정상 대조", "45세 M · 진단: 없음 · 위험: 정상 범위(BP 118/76, eGFR 95)", []),
]


def _has_chinese(t: str) -> bool:
    return any("一" <= ch <= "鿿" for ch in t)


def _valid(raw: str) -> dict | None:
    s = raw.strip()
    if s.startswith("```"):
        s = re.sub(r"^```[a-zA-Z]*\n?", "", s)
        s = re.sub(r"\n?```\s*$", "", s).strip()
    a, b = s.find("{"), s.rfind("}")
    if a == -1 or b <= a:
        return None
    try:
        o = json.loads(s[a:b + 1])
    except (ValueError, TypeError):
        return None
    return o if isinstance(o, dict) else None


def _distortions(text: str, facts) -> list[str]:
    bad = []
    for label, truth in facts:
        for n in re.findall(rf"(?:{label})[^\d\n]{{0,6}}(\d+(?:\.\d+)?)", text):
            try:
                if abs(float(n) - float(truth)) > 1e-6:
                    bad.append(f"{label}={n}(입력 {truth})")
            except ValueError:
                pass
    return bad


def evaluate(model: str) -> dict:
    from twin.clients.ai import AIClient
    from twin.prompts import NARRATIVE
    c = AIClient()
    res = {"model": model, "repro": True, "schema": True, "lang": True,
           "distortions": [], "latency_s": [], "richness": []}
    for _name, summary, facts in CASES:
        msgs = [{"role": "system", "content": NARRATIVE.text},
                {"role": "user", "content": f"환자(비식별): {summary}"}]
        c.chat(msgs, model=model)      # 워밍업 1회(버림) — 콜드 캐시 혼입 차단
        outs = []
        for _ in range(N_REPEAT):
            t0 = time.monotonic()
            outs.append(c.chat(msgs, model=model))
            res["latency_s"].append(time.monotonic() - t0)
        res["repro"] &= len(set(outs)) == 1
        res["lang"] &= not any(_has_chinese(o) for o in outs)
        parsed = [_valid(o) for o in outs]
        res["schema"] &= all(
            p and isinstance(p.get("status"), str) and p["status"]
            and isinstance(p.get("guidance"), list) and len(p["guidance"]) >= 1
            for p in parsed)
        p0 = parsed[0] or {}
        res["richness"].append(len(p0.get("cautions") or []) + len(p0.get("guidance") or []))
        # 수치 충실도: 현재상태 기술(status+cautions)만
        cur = " ".join([p0.get("status") or ""] + [str(x) for x in (p0.get("cautions") or [])])
        res["distortions"] += _distortions(cur, facts)
    return res


def run() -> int:
    from twin.config import settings
    print("=== 모델 교체 성능 동등성 비교 (PCCP L1) ===")
    print(f"고정 파라미터: temp={settings.ai_chat_temperature}·seed={settings.ai_chat_seed}"
          f"·max_tokens={settings.ai_chat_max_tokens}")
    print(f"케이스 {len(CASES)}종 × {N_REPEAT}회 × 모델 {len(CANDIDATES)}종\n")

    results = []
    for m in CANDIDATES:
        print(f"▶ {m} 평가 중...")
        r = evaluate(m)
        results.append(r)
        lat = r["latency_s"]
        print(f"   ①재현성={r['repro']} ②구조무결={r['schema']} ③언어안정={r['lang']} "
              f"④수치왜곡={len(r['distortions'])}건")
        print(f"   ⑤지연 평균 {sum(lat)/len(lat):.1f}s (최대 {max(lat):.1f}s) · "
              f"출력 항목수 {r['richness']}")
        if r["distortions"]:
            print(f"   ⚠ 왜곡: {r['distortions']}")
        print()

    cur, cand = results[0], results[1]
    ok = cand["repro"] and cand["schema"] and cand["lang"] and not cand["distortions"]
    cur_lat = sum(cur["latency_s"]) / len(cur["latency_s"])
    cand_lat = sum(cand["latency_s"]) / len(cand["latency_s"])
    print("=" * 46)
    print(f"후보 {cand['model']} 기술 기준 충족: {'✅ 예' if ok else '❌ 아니오'}")
    print(f"지연 비교: {cur['model']} {cur_lat:.1f}s → {cand['model']} {cand_lat:.1f}s "
          f"({cand_lat/cur_lat:.1f}×)")
    print(f"출력 풍부도: {sum(cur['richness'])} → {sum(cand['richness'])}")
    print("\n※ 기술 기준 충족은 [표8-1] '경미' 판정의 **필요조건**일 뿐이다. 실제 교체는 임상 유용성·"
          "지연 수용성·운영 부하를 함께 판단하고, 교체 시 model+digest 갱신·changelog 기록 필수.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(run())
