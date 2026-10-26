"""경량 서킷브레이커 (E1) — HIS/AI 외부 의존 장애 시 빠른 차단·부하 방지.

연속 실패 N회 → open(차단) T초 → 그 동안 호출 안 하고 즉시 실패(타임아웃 대기 회피).
프로세스 단위 상태(인스턴스 간 공유). /metrics로 상태 노출.
"""
from __future__ import annotations

import time


class Breaker:
    def __init__(self, name: str, threshold: int = 5, reset: float = 30.0) -> None:
        self.name = name
        self.threshold = threshold
        self.reset = reset
        self.failures = 0
        self.open_until = 0.0

    def allow(self) -> bool:
        return not (self.open_until and time.monotonic() < self.open_until)

    def record_success(self) -> None:
        self.failures = 0
        self.open_until = 0.0

    def record_failure(self) -> None:
        self.failures += 1
        if self.failures >= self.threshold:
            self.open_until = time.monotonic() + self.reset

    @property
    def state(self) -> str:
        if self.open_until and time.monotonic() < self.open_until:
            return "open"
        return "closed" if self.failures == 0 else "half"


_breakers: dict[str, Breaker] = {}


def breaker(name: str) -> Breaker:
    return _breakers.setdefault(name, Breaker(name))


def all_states() -> dict[str, str]:
    return {n: b.state for n, b in _breakers.items()}


# 알려진(실제 배선된) 외부 의존 서킷 사전 등록 → 첫 호출 전에도 /metrics에 노출(0=closed).
# 미등록 시 twin_circuit_open 메트릭 자체가 없어 Prometheus 알람이 베이스라인을 못 잡음(HIS팀 A1 피드백).
KNOWN_CIRCUITS = ("his", "ai", "pulse")
for _n in KNOWN_CIRCUITS:
    breaker(_n)


class CircuitOpen(RuntimeError):
    pass
