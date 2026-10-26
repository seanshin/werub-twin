"""감사 영속화·내보내기 단위 테스트 (E7) — DB 불필요 순수 로직."""
import logging

from twin.audit import (DBAuditHandler, audit_counters, current_actor,
                        parse_phi_access, reset_actor, set_actor, to_atna, to_csv)


def test_parse_phi_access():
    p = parse_phi_access("PHI_ACCESS resource=Patient/P-1 endpoint=clinical")
    assert p == {"resource": "Patient/P-1", "endpoint": "clinical"}
    # 비PHI 메시지는 무시
    assert parse_phi_access("startup ok") is None
    assert parse_phi_access("") is None
    # endpoint 누락 시 None
    assert parse_phi_access("PHI_ACCESS resource=PACS/studies")["endpoint"] is None


def test_actor_contextvar_roundtrip():
    tok = set_actor("dr.kim", "doctor", "10.0.0.5")
    a = current_actor()
    assert a["uid"] == "dr.kim" and a["role"] == "doctor" and a["ip"] == "10.0.0.5"
    reset_actor(tok)
    assert current_actor() == {}


def test_actor_defaults_unknown():
    tok = set_actor(None, None)
    a = current_actor()
    assert a["uid"] == "unknown" and a["role"] == "unknown"
    reset_actor(tok)


def test_to_csv():
    rows = [{"id": 1, "ts": "2026-06-10T00:00:00+00:00", "actor_uid": "admin",
             "actor_role": "admin", "action": "PHI_ACCESS", "resource": "Patient/1",
             "endpoint": "clinical", "source_ip": "1.2.3.4"}]
    csv_out = to_csv(rows)
    assert csv_out.splitlines()[0] == "id,ts,actor_uid,actor_role,action,resource,endpoint,source_ip"
    assert "admin" in csv_out and "Patient/1" in csv_out and "clinical" in csv_out


def test_to_atna_structure_and_escaping():
    rows = [{"id": 1, "ts": "2026-06-10T00:00:00+00:00", "actor_uid": "a&b",
             "actor_role": "doctor", "action": "PHI_ACCESS", "resource": "Patient/<1>",
             "endpoint": "clinical", "source_ip": "1.2.3.4"}]
    xml = to_atna(rows)
    assert "<AuditMessages>" in xml and "</AuditMessages>" in xml
    assert "<EventIdentification" in xml and "ActiveParticipant" in xml
    assert "ParticipantObjectIdentification" in xml
    # XML 특수문자 이스케이프(인젝션 방지)
    assert "<1>" not in xml and "&lt;1&gt;" in xml
    assert "a&b" not in xml and "a&amp;b" in xml


def test_db_handler_ignores_non_phi():
    # 비PHI 레코드는 DB 접근 없이 조용히 무시(예외 없음)
    h = DBAuditHandler()
    rec = logging.LogRecord("twin.audit", logging.INFO, __file__, 1, "hello world", None, None)
    h.emit(rec)  # 예외가 발생하지 않아야 함


def test_audit_counters_shape():
    c = audit_counters()
    assert set(c.keys()) == {"persisted", "failed"}
    assert isinstance(c["persisted"], int) and isinstance(c["failed"], int)
