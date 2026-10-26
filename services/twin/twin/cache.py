"""경량 TTL 캐시 (E8) — 반복 HIS 호출·DES 재계산 감소. 프로세스 단위.

비PHI 집계/시뮬 결과만 캐싱(짧은 TTL). PHI 온디맨드 경로는 캐싱 금지.
"""
from __future__ import annotations

import time
from typing import Any, Callable

_store: dict[str, tuple[Any, float]] = {}
hits = 0
misses = 0


def cached(key: str, ttl: float, fn: Callable[[], Any]) -> Any:
    global hits, misses
    now = time.monotonic()
    e = _store.get(key)
    if e and now < e[1]:
        hits += 1
        return e[0]
    misses += 1
    val = fn()
    _store[key] = (val, now + ttl)
    if len(_store) > 512:  # 단순 상한(오래된 것 정리)
        for k in [k for k, v in _store.items() if v[1] < now]:
            _store.pop(k, None)
    return val


def stats() -> dict:
    return {"hits": hits, "misses": misses, "size": len(_store)}
