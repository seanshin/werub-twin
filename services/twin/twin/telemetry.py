"""요청 계측 (perf-ux-enhancement P0) — 엔드포인트별 지연 p50/p95 + 요청당 HIS 호출 수.

**왜**: 성능 작업은 측정 우선(정적 추정은 v1.18.1서 두 번 반증). 지금은 "어느 카드 엔드포인트가
느린가·차트 1회에 HIS를 몇 번 부르는가"를 숫자로 말할 수 없다 → 미들웨어 계측을 신설해
/metrics(비PHI 집계)로 노출하고, 이후 P1b(위험카드 번들)·P2(keep-mounted)의 전후 효과를 실측한다.

**PHI 경계**: 집계 키는 **라우트 템플릿**(예: /api/v1/patients/{patient_id}/pe-severity)만 —
실제 환자 ID가 포함된 원시 경로는 절대 키로 쓰지 않는다(미매칭 경로는 "<unmatched>"로 뭉뚱그림).
값은 카운트·지연·호출수뿐(식별자 없음) → 비PHI 집계 원칙(cache.py와 동일 클래스) 준수.

HIS 호출 카운트는 요청 컨텍스트(contextvar) 단위 — HISClient._authed_get이 1 증가.
워커/백그라운드(요청 밖) 호출은 컨텍스트가 없어 집계에서 자연 제외된다.
"""
from __future__ import annotations

import threading
from collections import deque
from contextvars import ContextVar

# 요청당 HIS 호출 카운터 홀더(list[int] — contextvar 안에서 가변 갱신).
_his_ctx: ContextVar[list[int] | None] = ContextVar("twin_his_calls", default=None)

_lock = threading.Lock()
# route key → {"count": int, "his": int, "durs": deque[float](최근 200)}
_stats: dict[str, dict] = {}
_RING = 200          # 퍼센타일 표본(라우트당 최근 N — 메모리 상한·최근성 반영)
_MAX_ROUTES = 300    # 카디널리티 안전 상한(라우트 템플릿은 유한 — 방어적 캡)


def begin_request() -> object:
    """요청 시작 — HIS 호출 카운터 컨텍스트 설치. 반환 토큰은 end_request로 전달."""
    return _his_ctx.set([0])


def record_his_call() -> None:
    """HIS 논리 호출 1 증가(HISClient._authed_get 훅). 요청 밖(워커)이면 no-op."""
    holder = _his_ctx.get()
    if holder is not None:
        holder[0] += 1


def end_request(token: object, *, route: str, method: str, dur_ms: float) -> int:
    """요청 종료 — 집계 반영 후 이 요청의 HIS 호출 수 반환(응답 헤더용)."""
    holder = _his_ctx.get()
    his = holder[0] if holder else 0
    _his_ctx.reset(token)
    key = f"{method} {route}"
    with _lock:
        s = _stats.get(key)
        if s is None:
            if len(_stats) >= _MAX_ROUTES:
                return his              # 캡 초과 신규 라우트는 미집계(방어)
            s = _stats[key] = {"count": 0, "his": 0, "durs": deque(maxlen=_RING)}
        s["count"] += 1
        s["his"] += his
        s["durs"].append(dur_ms)
    return his


def _pct(sorted_vals: list[float], q: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(int(q * len(sorted_vals)), len(sorted_vals) - 1)
    return sorted_vals[idx]


def snapshot() -> list[dict]:
    """라우트별 집계 스냅샷(비PHI): route·count·hisCalls·p50/p95(ms, 최근 표본)."""
    with _lock:
        items = [(k, s["count"], s["his"], list(s["durs"])) for k, s in _stats.items()]
    out = []
    for key, count, his, durs in items:
        sv = sorted(durs)
        out.append({"route": key, "count": count, "hisCalls": his,
                    "p50Ms": round(_pct(sv, 0.50), 1), "p95Ms": round(_pct(sv, 0.95), 1)})
    return sorted(out, key=lambda x: -x["count"])


def reset() -> None:
    """테스트 전용 — 집계 초기화."""
    with _lock:
        _stats.clear()
