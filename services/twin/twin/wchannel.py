"""W.Channel(슬랙 호환) 알림 발신 — HMAC-SHA256 서명(X-HIS-Signature).

W.Channel 수신부가 HIS 6종 웹훅과 '동일하게' 검증한다:
    헤더  X-HIS-Signature: sha256=<hex>
    <hex> = HMAC_SHA256(secret, rawBody) 의 hex

★ 서명 대상은 '실제 전송하는 raw 바이트' 그 자체다. 직렬화를 1회만 수행하고
  그 바이트로 서명·전송한다(httpx json= 처럼 재직렬화하면 키순서/구분자/유니코드
  이스케이프 차이로 바이트가 달라져 검증이 깨진다 — content=raw 로 전송).

★ 비PHI: 기존 worker._notify 집계 규약 재사용(식별자 본문 미포함, 유형·심각도 집계만).
  알림 message에는 환자 ref가 포함될 수 있으므로 카드 본문에 넣지 않는다.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
from collections import Counter

from .config import settings

log = logging.getLogger("twin.wchannel")

# Slack/W.Channel attachment 색상 (심각도별)
_SEV_COLOR = {"high": "#e01e5a", "medium": "#ecb22e", "low": "#2eb67d"}
_SEV_RANK = {"high": 3, "medium": 2, "low": 1}


def sign(secret: str, raw: bytes) -> str:
    """HMAC-SHA256(secret, raw) → 'sha256=<hex>' (W.Channel/HIS 규약)."""
    return "sha256=" + hmac.new(secret.encode("utf-8"), raw, hashlib.sha256).hexdigest()


def _serialize(payload: dict) -> bytes:
    """전송 본문 직렬화 — 1회만. ensure_ascii=False(한글 그대로)·압축 구분자."""
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def build_card(new_alerts: list[dict]) -> dict:
    """신규 알림 → 슬랙 호환 리치카드(집계·비PHI). 식별자 미노출, 유형·심각도 집계만."""
    by_type = Counter(f"{a.get('severity')}:{a.get('type')}" for a in new_alerts)
    max_sev = max((str(a.get("severity", "")) for a in new_alerts),
                  key=lambda s: _SEV_RANK.get(s, 0), default="")
    fields = [{"title": k, "value": f"{v}건", "short": True} for k, v in by_type.items()]
    attachment = {
        "color": _SEV_COLOR.get(max_sev, "#717274"),
        "title": f"신규 위험 알림 {len(new_alerts)}건",
        "fields": fields,
        "footer": "Twin · risk.assessed",
    }
    if settings.twin_wchannel_link_base:
        attachment["title_link"] = settings.twin_wchannel_link_base.rstrip("/") + "/alerts"
    return {
        "text": f"🔔 [메디컬 트윈] 신규 알림 {len(new_alerts)}건",
        "attachments": [attachment],
        "source": "medical-twin",
        "count": len(new_alerts),
        "by_type": dict(by_type),
    }


def post(url: str, secret: str, payload: dict, *, timeout: float = 8.0) -> tuple[bool, int | None]:
    """카드 전송 — 직렬화 1회→(secret 있으면)서명→동일 바이트 전송. (성공여부, status)."""
    raw = _serialize(payload)
    headers = {"Content-Type": "application/json"}
    if secret:
        headers["X-HIS-Signature"] = sign(secret, raw)
    try:
        import httpx
        resp = httpx.post(url, content=raw, headers=headers, timeout=timeout)
        ok = 200 <= resp.status_code < 300
        if not ok:
            log.warning("W.Channel 응답 비정상 status=%s", resp.status_code)
        return ok, resp.status_code
    except Exception:  # noqa: BLE001
        log.warning("W.Channel 전송 실패")
        return False, None


def notify(new_alerts: list[dict]) -> bool:
    """설정 시 신규 알림 카드를 W.Channel로 발신. 미설정/빈 알림이면 무시."""
    if not settings.twin_wchannel_webhook or not new_alerts:
        return False
    ok, _ = post(settings.twin_wchannel_webhook, settings.twin_wchannel_secret,
                 build_card(new_alerts))
    return ok


def build_escalation_card(alert: dict) -> dict:
    """미ACK 중대 알림 에스컬레이션 카드(단건·비PHI). 식별자 미노출, 유형·심각도만."""
    sev = str(alert.get("severity", ""))
    a_type = str(alert.get("type", ""))
    return {
        "text": "⏫ [메디컬 트윈] 에스컬레이션 — 미ACK 알림",
        "attachments": [{
            "color": _SEV_COLOR.get(sev, "#717274"),
            "title": "⏫ 미ACK 중대 알림 에스컬레이션",
            "fields": [{"title": "유형", "value": f"{sev}:{a_type}", "short": True}],
            "footer": "Twin · escalation",
        }],
        "source": "medical-twin",
        "escalated": True,
    }


def notify_escalation(alert: dict) -> bool:
    """설정 시 에스컬레이션 카드를 W.Channel로 발신. 미설정이면 무시."""
    if not settings.twin_wchannel_webhook:
        return False
    ok, _ = post(settings.twin_wchannel_webhook, settings.twin_wchannel_secret,
                 build_escalation_card(alert))
    return ok


def send_test() -> int:
    """1건 테스트 발송(CLI). W.Channel 로그에서 HMAC ok 확인용. 반환=종료코드."""
    url = settings.twin_wchannel_webhook
    if not url:
        print("TWIN_WCHANNEL_WEBHOOK 미설정 — .env 설정 후 재실행")
        return 2
    sample = [{"severity": "high", "type": "risk.assessed"}]
    payload = build_card(sample)
    raw = _serialize(payload)
    secret = settings.twin_wchannel_secret
    sig = sign(secret, raw) if secret else "(무서명 — log-only 단계)"
    print(f"URL              : {url}")
    print(f"X-HIS-Signature  : {sig}")
    print(f"Body({len(raw)}B)      : {raw.decode('utf-8')}")
    ok, status = post(url, secret, payload)
    print(f"전송 {'성공' if ok else '실패'} (status={status})")
    return 0 if ok else 1


if __name__ == "__main__":  # python -m twin.wchannel
    import sys
    sys.exit(send_test())
