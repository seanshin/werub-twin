"""PulseClient 단위 테스트 (httpx mock·서킷브레이커) — 실 Pulse 호출 없음."""
import httpx
import pytest

from twin.clients.pulse import PulseClient


class _FakeResp:
    def __init__(self, status=200, payload=None):
        self.status_code = status
        self._payload = payload or {}

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError("err", request=None, response=None)


def test_simulate_posts_payload_and_parses(monkeypatch):
    captured = {}

    def fake_post(path, json=None):
        captured["path"] = path
        captured["json"] = json
        return _FakeResp(200, {"engine": "pulse-4.3.1", "trajectory": [{"t_s": 0}]})

    pc = PulseClient()
    monkeypatch.setattr(pc._client, "post", fake_post)
    out = pc.simulate(state="StandardMale",
                      actions=[{"type": "hemorrhage", "severity": 0.5}],
                      duration_s=120, sample_s=30)
    assert captured["path"] == "/simulate"
    assert captured["json"]["state"] == "StandardMale"
    assert captured["json"]["duration_s"] == 120
    assert out["engine"] == "pulse-4.3.1"
    assert out["trajectory"] == [{"t_s": 0}]


def test_circuit_opens_after_failures(monkeypatch):
    from twin import circuit
    circuit._breakers.pop("pulse", None)  # 깨끗한 브레이커

    def boom(path, json=None):
        raise httpx.ConnectError("down")

    pc = PulseClient()
    monkeypatch.setattr(pc._client, "post", boom)
    # 연속 실패로 브레이커 임계(5) 초과 → 이후 CircuitOpen
    for _ in range(5):
        with pytest.raises(httpx.ConnectError):
            pc.simulate(state="StandardMale", actions=[], duration_s=60, sample_s=30)
    with pytest.raises(circuit.CircuitOpen):
        pc.simulate(state="StandardMale", actions=[], duration_s=60, sample_s=30)
