"""W.Channel 서명 발신 — HMAC raw-byte 일치·비PHI 집계·무서명(log-only)·미설정 무시."""
import hashlib
import hmac

from twin import wchannel


def test_sign_matches_reference_hmac():
    secret = "test-only-wchannel-hmac-secret"
    raw = b'{"text":"hi"}'
    expect = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    assert wchannel.sign(secret, raw) == expect


def test_signature_is_over_exact_sent_bytes(monkeypatch):
    """★핵심: 서명한 바이트 == 실제 전송 바이트(재직렬화 금지). 검증부와 동일해야 함."""
    secret = "s3cr3t"
    sent = {}
    import httpx
    monkeypatch.setattr(httpx, "post",
                        lambda url, content, headers, timeout: sent.update(
                            url=url, content=content, headers=headers) or _Resp(200))
    payload = wchannel.build_card([{"severity": "high", "type": "risk.assessed"}])
    ok, status = wchannel.post("http://hook", secret, payload)
    assert ok and status == 200
    # 수신부가 하는 그대로: 전송 바이트로 재검증
    recomputed = wchannel.sign(secret, sent["content"])
    assert sent["headers"]["X-HIS-Signature"] == recomputed
    assert sent["headers"]["Content-Type"] == "application/json"
    assert isinstance(sent["content"], bytes)


def test_unsigned_when_no_secret(monkeypatch):
    """log-only 단계: secret 없으면 X-HIS-Signature 헤더 미부착."""
    sent = {}
    import httpx
    monkeypatch.setattr(httpx, "post",
                        lambda url, content, headers, timeout: sent.update(headers=headers) or _Resp(200))
    wchannel.post("http://hook", "", wchannel.build_card([{"severity": "low", "type": "x"}]))
    assert "X-HIS-Signature" not in sent["headers"]


def test_build_card_is_nonphi_aggregate():
    """비PHI: 식별자 미노출 — 유형·심각도 집계(severity:type)만, 색상=최고 심각도."""
    card = wchannel.build_card([
        {"severity": "high", "type": "patient_high_risk", "message": "고위험 환자: PatientRef/123"},
        {"severity": "medium", "type": "bed_capacity", "message": "병상 부족"},
    ])
    assert card["count"] == 2
    assert all(":" in k for k in card["by_type"])           # severity:type 집계키
    assert card["attachments"][0]["color"] == "#e01e5a"     # high 우선 색
    # 환자 식별자가 본문 어디에도 없어야 함
    import json
    assert "PatientRef" not in json.dumps(card, ensure_ascii=False)


def test_notify_disabled_without_webhook(monkeypatch):
    from twin.config import settings
    monkeypatch.setattr(settings, "twin_wchannel_webhook", "")
    import httpx
    monkeypatch.setattr(httpx, "post", lambda *a, **k: (_ for _ in ()).throw(AssertionError("불가")))
    assert wchannel.notify([{"severity": "high", "type": "x"}]) is False   # 예외 없어야 함


def test_notify_sends_when_configured(monkeypatch):
    from twin.config import settings
    monkeypatch.setattr(settings, "twin_wchannel_webhook", "http://hook")
    monkeypatch.setattr(settings, "twin_wchannel_secret", "abc")
    captured = {}
    import httpx
    monkeypatch.setattr(httpx, "post",
                        lambda url, content, headers, timeout: captured.update(headers=headers) or _Resp(200))
    assert wchannel.notify([{"severity": "high", "type": "risk.assessed"}]) is True
    assert captured["headers"]["X-HIS-Signature"].startswith("sha256=")


def test_escalation_card_is_nonphi_signed(monkeypatch):
    from twin.config import settings
    monkeypatch.setattr(settings, "twin_wchannel_webhook", "http://hook")
    monkeypatch.setattr(settings, "twin_wchannel_secret", "abc")
    captured = {}
    import httpx
    monkeypatch.setattr(httpx, "post",
                        lambda url, content, headers, timeout: captured.update(
                            content=content, headers=headers) or _Resp(200))
    ok = wchannel.notify_escalation({"type": "icu_news2", "severity": "high",
                                     "message": "ICU NEWS2 고위험: 병상 PatientRef/9"})
    assert ok is True
    assert captured["headers"]["X-HIS-Signature"].startswith("sha256=")
    body = captured["content"].decode("utf-8")
    assert "에스컬레이션" in body and "high:icu_news2" in body
    assert "PatientRef" not in body                    # 비PHI: 식별자 미노출


def test_escalation_poll_sends_wchannel_once(client, admin_headers, monkeypatch):
    """escalation_poll → W.Channel 1회 발신(여러 룰 매칭해도 alert별 1회)."""
    from datetime import datetime, timedelta, timezone

    from twin import alert_dispatch as ad
    monkeypatch.setattr(ad, "_apprise_send", lambda urls, t, b: True)
    wch_calls = {"n": 0}
    monkeypatch.setattr(wchannel, "notify_escalation",
                        lambda alert: (wch_calls.update(n=wch_calls["n"] + 1) or True))
    # 동일 알림에 매칭되는 룰 2개 → W.Channel은 1회만
    for nm in ("ea", "eb"):
        client.post("/api/v1/alert-rules",
                    json={"name": nm, "match_type": "*", "match_severity": "*",
                          "channels": ["c"], "escalate_after_min": 10, "escalate_channels": ["c"]},
                    headers=admin_headers)
    from twin.db import SessionLocal
    from twin.models import AlertChannel, AlertState
    with SessionLocal() as db:
        db.add(AlertChannel(name="c", target="json://x"))
        old = datetime.now(timezone.utc) - timedelta(minutes=20)
        db.add(AlertState(key="kw", type="er_critical", severity="high", target="emergency",
                          status="active", first_seen=old, last_seen=old))
        db.commit()
        ad.escalation_poll(db)
    assert wch_calls["n"] == 1                          # 룰 2개라도 alert별 1회


def test_build_card_title_link_when_base_set(monkeypatch):
    from twin.config import settings
    monkeypatch.setattr(settings, "twin_wchannel_link_base", "https://twin.example.org/")
    card = wchannel.build_card([{"severity": "high", "type": "x"}])
    assert card["attachments"][0]["title_link"] == "https://twin.example.org/alerts"


def test_post_non_2xx_returns_false(monkeypatch):
    import httpx
    monkeypatch.setattr(httpx, "post", lambda url, content, headers, timeout: _Resp(500))
    ok, status = wchannel.post("http://hook", "s", {"text": "x"})
    assert ok is False and status == 500


def test_post_exception_returns_none(monkeypatch):
    import httpx

    def boom(url, content, headers, timeout):
        raise RuntimeError("network down")
    monkeypatch.setattr(httpx, "post", boom)
    ok, status = wchannel.post("http://hook", "s", {"text": "x"})
    assert ok is False and status is None


def test_send_test_cli(monkeypatch, capsys):
    from twin.config import settings
    monkeypatch.setattr(settings, "twin_wchannel_webhook", "")
    assert wchannel.send_test() == 2                    # 미설정 → 종료코드 2
    monkeypatch.setattr(settings, "twin_wchannel_webhook", "http://hook")
    monkeypatch.setattr(settings, "twin_wchannel_secret", "abc")
    import httpx
    monkeypatch.setattr(httpx, "post", lambda url, content, headers, timeout: _Resp(200))
    assert wchannel.send_test() == 0                    # 발송 성공 → 0
    out = capsys.readouterr().out
    assert "X-HIS-Signature" in out and "성공" in out


class _Resp:
    def __init__(self, code):
        self.status_code = code
