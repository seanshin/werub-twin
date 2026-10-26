"""PHI 접근 감사 영속화 (E7) — ATNA 지향.

설계: 기존 `audit.info("PHI_ACCESS resource=... endpoint=...")` 호출(15+곳)을 **무수정**으로
영속화한다. 미들웨어가 요청별 actor(uid/role/ip)를 contextvar에 세팅 → 로깅 핸들러가
PHI_ACCESS 레코드를 파싱해 `audit_logs`에 적재. 로깅은 절대 요청을 깨뜨리지 않는다(전부 가드).

하이브리드 PHI: 환자 식별자는 resource 참조로만 기록(접근 사실), 임상 페이로드 미저장.
"""
from __future__ import annotations

import contextvars
import csv
import io
import logging
import re
from datetime import datetime
from xml.sax.saxutils import escape, quoteattr

_actor: contextvars.ContextVar[dict] = contextvars.ContextVar("twin_actor", default={})

# 감사 적재 카운터 — 비차단 best-effort라 유실이 조용히 발생할 수 있어 /metrics로 가시화(컴플라이언스).
_counters = {"persisted": 0, "failed": 0}


def audit_counters() -> dict:
    return dict(_counters)

# "PHI_ACCESS resource=Patient/P-1 endpoint=clinical" → {resource, endpoint}
_RE_RESOURCE = re.compile(r"resource=(\S+)")
_RE_ENDPOINT = re.compile(r"endpoint=(\S+)")


def set_actor(uid: str | None, role: str | None, ip: str | None = None):
    """요청 actor를 컨텍스트에 세팅(미들웨어). 반환 토큰으로 reset."""
    return _actor.set({"uid": uid or "unknown", "role": role or "unknown", "ip": ip})


def reset_actor(token) -> None:
    try:
        _actor.reset(token)
    except (ValueError, LookupError):
        pass


def current_actor() -> dict:
    return _actor.get()


def parse_phi_access(message: str) -> dict | None:
    """PHI_ACCESS 로그 메시지 → {resource, endpoint}. 형식 불일치 시 None."""
    if not message or not message.startswith("PHI_ACCESS"):
        return None
    r = _RE_RESOURCE.search(message)
    e = _RE_ENDPOINT.search(message)
    return {"resource": r.group(1) if r else None, "endpoint": e.group(1) if e else None}


class DBAuditHandler(logging.Handler):
    """twin.audit 로거에 부착 — PHI_ACCESS 레코드를 audit_logs에 영속(가드·비차단 best-effort)."""

    def emit(self, record: logging.LogRecord) -> None:  # noqa: D401
        try:
            parsed = parse_phi_access(record.getMessage())
            if parsed is None:
                return
            actor = current_actor()
            from .db import SessionLocal
            from .models import AuditLog
            db = SessionLocal()
            try:
                db.add(AuditLog(
                    actor_uid=actor.get("uid", "unknown"),
                    actor_role=actor.get("role", "unknown"),
                    action="PHI_ACCESS",
                    resource=(parsed["resource"] or "")[:128] or None,
                    endpoint=(parsed["endpoint"] or "")[:64] or None,
                    source_ip=(actor.get("ip") or None),
                ))
                db.commit()
                _counters["persisted"] += 1
            finally:
                db.close()
        except Exception:  # noqa: BLE001 — 감사 적재 실패가 요청을 깨면 안 됨
            _counters["failed"] += 1


def install_db_audit_handler() -> None:
    """앱 시작 시 1회 부착(중복 방지). 감사는 전역 로그레벨과 무관하게 항상 기록(컴플라이언스)."""
    logger = logging.getLogger("twin.audit")
    logger.setLevel(logging.INFO)  # 전역 WARNING이어도 PHI_ACCESS는 반드시 적재
    logger.propagate = True        # 기존 stdout 로깅 유지
    if any(isinstance(h, DBAuditHandler) for h in logger.handlers):
        return
    logger.addHandler(DBAuditHandler())


# ── 내보내기 포맷터 (순수 함수 — DB 불필요, 단위 테스트 대상) ───────────────

def _iso(v) -> str:
    if isinstance(v, datetime):
        return v.isoformat()
    return str(v) if v is not None else ""


def to_csv(rows: list[dict]) -> str:
    """감사 로그 → CSV(스프레드시트·SIEM 적재용)."""
    cols = ["id", "ts", "actor_uid", "actor_role", "action", "resource", "endpoint", "source_ip"]
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
    w.writeheader()
    for r in rows:
        w.writerow({c: _iso(r.get(c)) for c in cols})
    return buf.getvalue()


def to_atna(rows: list[dict]) -> str:
    """감사 로그 → IHE ATNA / RFC 3881 AuditMessage XML(지향). SIEM/감사저장소 상호운용."""
    out = ['<?xml version="1.0" encoding="UTF-8"?>', "<AuditMessages>"]
    for r in rows:
        out.append("  <AuditMessage>")
        out.append(
            '    <EventIdentification EventActionCode="R" '
            f"EventDateTime={quoteattr(_iso(r.get('ts')))} EventOutcomeIndicator=\"0\">"
        )
        out.append('      <EventID code="110110" displayName="Patient Record" codeSystemName="DCM"/>')
        out.append("    </EventIdentification>")
        out.append(
            f"    <ActiveParticipant UserID={quoteattr(str(r.get('actor_uid', 'unknown')))} "
            "UserIsRequestor=\"true\">"
        )
        out.append(f"      <RoleIDCode code={quoteattr(str(r.get('actor_role', 'unknown')))}/>")
        if r.get("source_ip"):
            out.append(
                f"      <NetworkAccessPointID>{escape(str(r.get('source_ip')))}</NetworkAccessPointID>"
            )
        out.append("    </ActiveParticipant>")
        out.append(
            f"    <ParticipantObjectIdentification ParticipantObjectID={quoteattr(str(r.get('resource', '')))} "
            'ParticipantObjectTypeCode="1" ParticipantObjectTypeCodeRole="1">'
        )
        out.append(
            f"      <ParticipantObjectDetail type=\"endpoint\" value={quoteattr(str(r.get('endpoint', '')))}/>"
        )
        out.append("    </ParticipantObjectIdentification>")
        out.append("  </AuditMessage>")
    out.append("</AuditMessages>")
    return "\n".join(out)
