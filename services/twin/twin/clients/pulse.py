"""Pulse 생리엔진 마이크로서비스 클라이언트 (SOUP-18·POC 조건부 채택).

별도 컨테이너 `pulse-poc`(twin-net 내부 DNS `http://pulse-poc:8300`)를 HTTP로 소비.
worker 한정 사용(비동기 잡) — 트윈 API 프로세스는 호출하지 않음. 서킷브레이커로 장애 격리.
"""
from __future__ import annotations

from typing import Any

import httpx

from ..config import settings


class PulseClient:
    def __init__(self) -> None:
        self._base = settings.pulse_base_url.rstrip("/")
        # sim wall-time이 horizon에 비례(~/12) — read 타임아웃 넉넉히(비동기 워커 호출).
        self._client = httpx.Client(
            base_url=self._base,
            timeout=httpx.Timeout(connect=10.0, read=300.0, write=30.0, pool=10.0),
        )

    def _post(self, path: str, body: dict) -> Any:
        """서킷브레이커 + POST. Pulse 장애 시 빠른 차단."""
        from ..circuit import CircuitOpen, breaker

        br = breaker("pulse")
        if not br.allow():
            raise CircuitOpen("Pulse 서킷 열림(연속 실패 차단)")
        try:
            r = self._client.post(path, json=body)
            (br.record_failure if r.status_code >= 500 else br.record_success)()
            r.raise_for_status()
            return r.json()
        except Exception:
            br.record_failure()
            raise

    def simulate(
        self,
        *,
        state: str,
        actions: list[dict],
        duration_s: float,
        sample_s: float,
    ) -> dict:
        """사전안정화 state + 개입 → vitals 궤적. {engine, state, actions, trajectory}."""
        return self._post(
            "/simulate",
            {"state": state, "actions": actions, "duration_s": duration_s, "sample_s": sample_s},
        )

    def calibrate(
        self,
        *,
        target_vitals: dict,
        demographics: dict,
        conditions: list[str],
    ) -> dict:
        """환자별 정밀 캘리브(역문제) — pulse-poc에서 insult 역탐색 실행.

        설계: `docs/01-plan/features/pulse-patient-calibration.plan.md`. 알고리즘은
        `sim/pulse_calibrate.py`(P0·합성 자기검증 완료). 역탐색은 각 평가마다 정상상태 sim이
        필요해 **pulse-poc 내부에서 실행**(N회 왕복 회피·plan §7) — 트윈은 단일 호출로 위임.

        ⚠️ **P1 활성화**: pulse-poc `/calibrate`는 실데이터 게이트 후 배포(§9 P1). 실 Pulse·실 vitals
        없이는 검증 불가. 미수렴 → 응답 `calibrated=false`(전형 환자 폴백). What-if/탐색 한정·비진단.
        """
        return self._post(
            "/calibrate",
            {"target": target_vitals, "demographics": demographics, "conditions": conditions},
        )

    def health(self) -> Any:
        r = self._client.get("/health")
        r.raise_for_status()
        return r.json()
