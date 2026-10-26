"""회복탄력성 — 서킷브레이커 상태머신 + HIS 외부의존 실패주입.

의료 시스템은 '정확함'만큼 '안전하게 실패함'이 중요. 외부 의존(HIS) 장애 시
빠른 차단(타임아웃 대기 회피)·즉시 실패·자동 복구가 검증돼야 함.
기존엔 서킷 사전등록 1건만 테스트 — 상태 전이·HIS 통합은 미검증 공백이었음.
"""
import time

import httpx
import pytest

from twin.circuit import Breaker, CircuitOpen, breaker


# ─────────────────────────────────────────────────────────────
# A. Breaker 상태머신 (격리된 fresh 인스턴스)
# ─────────────────────────────────────────────────────────────
def test_breaker_starts_closed():
    b = Breaker("t", threshold=3)
    assert b.allow() is True and b.state == "closed"


def test_breaker_opens_at_threshold():
    b = Breaker("t", threshold=3, reset=30)
    b.record_failure()
    b.record_failure()
    assert b.state == "half" and b.allow() is True   # 임계 미만 = half-open(아직 허용)
    b.record_failure()                                # 임계 도달
    assert b.state == "open" and b.allow() is False   # 차단


def test_breaker_success_resets():
    b = Breaker("t", threshold=2)
    b.record_failure()
    b.record_failure()
    assert b.state == "open"
    b.record_success()
    assert b.failures == 0 and b.state == "closed" and b.allow() is True


def test_breaker_reset_window_recovers():
    """open 윈도우 만료 후 다시 허용(half-open 복구)."""
    b = Breaker("t", threshold=1, reset=30)
    b.record_failure()
    assert b.state == "open" and b.allow() is False
    b.open_until = time.monotonic() - 0.01           # 리셋 윈도우 경과 시뮬
    assert b.allow() is True and b.state == "half"    # 복구(재시도 허용)


# ─────────────────────────────────────────────────────────────
# B. HIS 클라이언트 서킷 통합 — 실패주입
# ─────────────────────────────────────────────────────────────
class _FakeResp:
    def __init__(self, status):
        self.status_code = status

    def json(self):
        return {}


class _FakeHTTP:
    """주입형 가짜 httpx.Client — get 호출 횟수·응답/예외 제어."""
    def __init__(self, status=500, raise_exc=None):
        self.status = status
        self.raise_exc = raise_exc
        self.calls = 0

    def get(self, path, params=None, headers=None):
        self.calls += 1
        if self.raise_exc:
            raise self.raise_exc
        return _FakeResp(self.status)


@pytest.fixture
def fresh_his_breaker():
    """프로세스 공유 'his' 서킷 격리 — 테스트 전후 리셋."""
    br = breaker("his")
    br.failures = 0
    br.open_until = 0.0
    yield br
    br.failures = 0
    br.open_until = 0.0


def _his_client(fake):
    from twin.clients.his import HISClient
    c = HISClient()
    c._client = fake
    return c


def test_his_circuit_opens_on_repeated_5xx(fresh_his_breaker):
    """HIS 연속 500 → 임계 도달 시 서킷 open."""
    fake = _FakeHTTP(status=500)
    c = _his_client(fake)
    for _ in range(fresh_his_breaker.threshold):
        c._authed_get("/api/v1/beds/list")
    assert fresh_his_breaker.state == "open"


def test_his_circuit_fast_fails_without_http_when_open(fresh_his_breaker):
    """서킷 open 상태 → HTTP 호출 없이 즉시 CircuitOpen(타임아웃 대기 회피)."""
    fresh_his_breaker.open_until = time.monotonic() + 100   # 강제 open
    fake = _FakeHTTP(status=200)
    c = _his_client(fake)
    with pytest.raises(CircuitOpen):
        c._authed_get("/api/v1/beds/list")
    assert fake.calls == 0   # 핵심: 차단 중엔 실제 HTTP 미발생


def test_his_circuit_records_failure_on_exception(fresh_his_breaker):
    """연결 예외도 실패로 기록 + 재전파."""
    fake = _FakeHTTP(raise_exc=httpx.ConnectError("refused"))
    c = _his_client(fake)
    with pytest.raises(httpx.ConnectError):
        c._authed_get("/api/v1/beds/list")
    assert fresh_his_breaker.failures == 1


def test_his_success_resets_failures(fresh_his_breaker):
    """누적 실패(임계 미만) 후 성공 → 실패 카운터 리셋(복구)."""
    fake_fail = _FakeHTTP(status=500)
    c = _his_client(fake_fail)
    c._authed_get("/api/v1/beds/list")
    c._authed_get("/api/v1/beds/list")
    assert fresh_his_breaker.failures == 2
    c._client = _FakeHTTP(status=200)   # HIS 회복
    c._authed_get("/api/v1/beds/list")
    assert fresh_his_breaker.failures == 0 and fresh_his_breaker.state == "closed"


# ─────────────────────────────────────────────────────────────
# C. 429 rate-limit 백오프 재시도 (차트 대량 동시 FHIR 호출 대응)
# ─────────────────────────────────────────────────────────────
class _RespH:
    def __init__(self, status):
        self.status_code = status
        self.headers: dict = {}

    def json(self):
        return {}


class _SeqHTTP:
    """상태 시퀀스 반환(마지막 값 반복) — 429 흡수 검증."""
    def __init__(self, statuses):
        self.statuses = list(statuses)
        self.calls = 0

    def get(self, path, params=None, headers=None):
        self.calls += 1
        return _RespH(self.statuses[min(self.calls - 1, len(self.statuses) - 1)])


def test_his_429_backoff_retry_then_success(fresh_his_breaker, monkeypatch):
    """429 → 짧은 백오프 재시도 → 200 성공(transient rate limit 흡수)."""
    import twin.clients.his as hismod
    monkeypatch.setattr(hismod.time, "sleep", lambda *_a, **_k: None)   # 백오프 즉시
    c = _his_client(_SeqHTTP([429, 200]))
    r = c._authed_get("/fhir/R4/Observation")
    assert r.status_code == 200 and c._client.calls == 2
    assert fresh_his_breaker.state != "open"   # 429는 서킷 트립 안 함(서버 장애 아님)


def test_his_429_persistent_returns_429_no_circuit_trip(fresh_his_breaker, monkeypatch):
    """지속 429 → 초기+2 재시도 후 429 반환(호출부가 502)·서킷 미트립."""
    import twin.clients.his as hismod
    monkeypatch.setattr(hismod.time, "sleep", lambda *_a, **_k: None)
    c = _his_client(_SeqHTTP([429, 429, 429, 429]))
    r = c._authed_get("/fhir/R4/Observation")
    assert r.status_code == 429 and c._client.calls == 3   # 초기 1 + 재시도 2
    assert fresh_his_breaker.state != "open"


def test_retry_after_header_parsed(monkeypatch):
    """Retry-After(초) 파싱 — 정수 초만·비수치 None."""
    from twin.clients.his import _retry_after_s
    class _R:
        def __init__(self, h): self.headers = h
    assert _retry_after_s(_R({"Retry-After": "1"})) == 1.0
    assert _retry_after_s(_R({})) is None
    assert _retry_after_s(_R({"Retry-After": "soon"})) is None


# ─────────────────────────────────────────────────────────────
# D. AI 클라이언트 서킷 통합 — 실패주입 (HIS와 동일 패턴·read 180s 대기 회피)
# ─────────────────────────────────────────────────────────────
class _RespA:
    def __init__(self, status):
        self.status_code = status

    def json(self):
        return {}


class _FakeAIHTTP:
    """주입형 가짜 httpx.Client — request()만 구현(AIClient._request 경유)."""
    def __init__(self, status=500, raise_exc=None):
        self.status = status
        self.raise_exc = raise_exc
        self.calls = 0

    def request(self, method, url, **kwargs):
        self.calls += 1
        if self.raise_exc:
            raise self.raise_exc
        return _RespA(self.status)


@pytest.fixture
def fresh_ai_breaker():
    br = breaker("ai")
    br.failures, br.open_until = 0, 0.0
    yield br
    br.failures, br.open_until = 0, 0.0


def _ai_client(fake):
    from twin.clients.ai import AIClient
    c = AIClient()
    c._client = fake
    return c


def test_ai_registered_in_known_circuits():
    """'ai' 서킷 사전등록 → 첫 호출 전에도 /metrics 베이스라인 노출(HIS팀 A1 사유)."""
    from twin.circuit import KNOWN_CIRCUITS, all_states
    assert "ai" in KNOWN_CIRCUITS
    assert "ai" in all_states()


def test_pulse_registered_in_known_circuits():
    """'pulse' 서킷 사전등록 — clients/pulse.py가 breaker('pulse') 사용 → 메트릭 베이스라인 노출."""
    from twin.circuit import KNOWN_CIRCUITS, all_states
    assert "pulse" in KNOWN_CIRCUITS
    assert "pulse" in all_states()


def test_ai_circuit_opens_on_repeated_5xx(fresh_ai_breaker):
    """AI 서버 연속 500 → 임계 도달 시 서킷 open(read 180s 대기 회피)."""
    c = _ai_client(_FakeAIHTTP(status=500))
    for _ in range(fresh_ai_breaker.threshold):
        c._request("POST", "/api/medical/reference", json={})
    assert fresh_ai_breaker.state == "open"


def test_ai_circuit_fast_fails_without_http_when_open(fresh_ai_breaker):
    """서킷 open → HTTP 호출 없이 즉시 CircuitOpen."""
    fresh_ai_breaker.open_until = time.monotonic() + 100
    fake = _FakeAIHTTP(status=200)
    c = _ai_client(fake)
    with pytest.raises(CircuitOpen):
        c._request("POST", "/api/chat", json={})
    assert fake.calls == 0


def test_ai_circuit_records_failure_on_exception(fresh_ai_breaker):
    """연결 예외도 실패로 기록 + 재전파."""
    c = _ai_client(_FakeAIHTTP(raise_exc=httpx.ConnectError("refused")))
    with pytest.raises(httpx.ConnectError):
        c._request("POST", "/api/chat", json={})
    assert fresh_ai_breaker.failures == 1


def test_ai_4xx_does_not_trip_circuit(fresh_ai_breaker):
    """4xx(비식별 거부 400 등)는 서버 장애 아님 → 서킷 트립 안 함(성공 처리)."""
    c = _ai_client(_FakeAIHTTP(status=400))
    for _ in range(5):
        c._request("POST", "/api/medical/physiology", json={})
    assert fresh_ai_breaker.state == "closed" and fresh_ai_breaker.failures == 0


def test_ai_success_resets_failures(fresh_ai_breaker):
    """누적 실패(임계 미만) 후 성공 → 실패 카운터 리셋."""
    c = _ai_client(_FakeAIHTTP(status=500))
    c._request("POST", "/api/chat", json={})
    assert fresh_ai_breaker.failures == 1
    c._client = _FakeAIHTTP(status=200)   # AI 회복
    c._request("POST", "/api/chat", json={})
    assert fresh_ai_breaker.failures == 0 and fresh_ai_breaker.state == "closed"


def test_ai_ping_bypasses_circuit(fresh_ai_breaker):
    """ping은 서킷 미경유 — 헬스체크 실패가 서킷 트립하면 안 됨(HIS.ping 동일)."""
    class _PingFake:
        def get(self, url, headers=None, timeout=None):
            raise httpx.ConnectError("down")
    c = _ai_client(_PingFake())
    assert c.ping() is False
    assert fresh_ai_breaker.failures == 0   # ping 실패는 서킷에 무영향
