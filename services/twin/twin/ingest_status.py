"""인제스트 신선도 상태 (E1) — 워커가 매 사이클 기록, API/metrics가 조회. Redis 저장."""
from __future__ import annotations

import json
from datetime import datetime, timezone

from .db import get_redis

_KEY = "twin:ingest_status"


def set_status(d: dict) -> None:
    try:
        get_redis().set(_KEY, json.dumps(d))
    except Exception:  # noqa: BLE001
        pass


def get_status() -> dict | None:
    try:
        v = get_redis().get(_KEY)
        return json.loads(v) if v else None
    except Exception:  # noqa: BLE001
        return None


def age_seconds() -> int | None:
    st = get_status()
    if not st or not st.get("ts"):
        return None
    try:
        t = datetime.fromisoformat(st["ts"])
        if t.tzinfo is None:
            t = t.replace(tzinfo=timezone.utc)
        return int((datetime.now(timezone.utc) - t).total_seconds())
    except Exception:  # noqa: BLE001
        return None
