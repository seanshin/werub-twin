"""X3 실시간 대시보드 SSE — Redis 버전키 변경감지(2s 폴링), 비PHI 집계만.

설계(platform-expansion-v2 §3): 워커가 인제스트/알림 변경 시 `twin:events:ver` INCR →
본 스트림이 변경 시에만 DB 집계 1회 후 update 이벤트 방출. 끊기면 클라이언트가 폴링 폴백.
인증 필수(main.py dependencies) — organ/stream과 달리 집계라도 무인증 노출 금지.
"""
from __future__ import annotations

import asyncio
import json
import time

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from ..alerts import active_alerts, compute_summary
from ..config import settings
from ..db import SessionLocal, get_redis

router = APIRouter(prefix="/api/v1/stream", tags=["stream"])

MAX_LIFETIME_SEC = 1800   # 연결당 최대 30분 (재접속 유도)
POLL_SEC = 2.0            # 버전키 비교 주기 (알림 반영 ≤2s)
PING_SEC = 15.0           # 무변경 keepalive

_active_clients = 0


def _snapshot() -> dict:
    """비PHI 집계 페이로드 — 환자 식별자 없음 (compute_summary/active_alerts 기존 형식)."""
    with SessionLocal() as db:
        return {"kpi": compute_summary(db), "alerts": active_alerts(db)}


def _sse(event: str, data: dict | list) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


@router.get("/dashboard")
async def dashboard_stream() -> StreamingResponse:
    global _active_clients
    # M1: 체크와 증가를 핸들러 동기 구간에서 원자적 처리(체크-증가 사이 await 없음) → 상한 초과 경쟁 차단
    if _active_clients >= settings.stream_max_clients:
        raise HTTPException(status_code=503,
                            detail={"error": {"code": "STREAM_BUSY",
                                              "message": f"동시 스트림 상한({settings.stream_max_clients}) 초과"}})
    _active_clients += 1

    async def gen():
        global _active_clients
        try:
            r = get_redis()
            last_ver = r.get("twin:events:ver")
            yield _sse("snapshot", _snapshot())
            started = time.monotonic()
            last_emit = started
            while time.monotonic() - started < MAX_LIFETIME_SEC:
                await asyncio.sleep(POLL_SEC)
                try:
                    ver = r.get("twin:events:ver")
                except Exception:  # noqa: BLE001
                    ver = last_ver  # Redis 순단은 ping으로 유지, 다음 주기 재시도
                if ver != last_ver:
                    last_ver = ver
                    yield _sse("update", _snapshot())
                    last_emit = time.monotonic()
                elif time.monotonic() - last_emit >= PING_SEC:
                    yield _sse("ping", {})
                    last_emit = time.monotonic()
            yield _sse("end", {})
        finally:
            _active_clients -= 1

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
