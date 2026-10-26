"""트윈 도메인 모델 (Design §9 데이터 모델 기반, 경량화).

Twin       : 트윈 인스턴스 레지스트리 (병상/병동/기기/환자/장기)
TwinState  : 트윈 상태 시계열 스냅샷
SimJob     : What-if 시뮬레이션 잡 + 결과
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, BigInteger, DateTime, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Twin(Base):
    __tablename__ = "twins"

    twin_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    twin_type: Mapped[str] = mapped_column(String(32), index=True)  # facility|device|patient|organ
    tenant_id: Mapped[str] = mapped_column(String(64), default="hospital-run", index=True)
    model: Mapped[str] = mapped_column(String(64), default="generic.v1")
    name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    relations: Mapped[list | None] = mapped_column(JSON, default=list)
    current_state: Mapped[dict | None] = mapped_column(JSON, default=dict)
    data_sources: Mapped[list | None] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


class TwinState(Base):
    __tablename__ = "twin_states"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    twin_id: Mapped[str] = mapped_column(String(128), index=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    state: Mapped[dict] = mapped_column(JSON)

    __table_args__ = (Index("ix_twin_states_twin_ts", "twin_id", "ts"),)


class AlertState(Base):
    """알림 라이프사이클 — 생성·확인(ack)·해소 추적(E3). 비PHI(식별자/유형만)."""
    __tablename__ = "alert_states"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)  # hash(type:target)
    type: Mapped[str] = mapped_column(String(40))
    severity: Mapped[str] = mapped_column(String(16))
    target: Mapped[str | None] = mapped_column(String(128), nullable=True)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="active", index=True)  # active|acked|resolved
    acked_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    acked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AuditLog(Base):
    """PHI 접근 감사 로그 (E7) — ATNA 지향. 누가(actor)·언제(ts)·무엇(resource)·어디(endpoint).

    하이브리드 PHI: 환자 식별자는 resource에 참조로만 기록(파생/접근사실), 임상 페이로드 미저장.
    """
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"),
                                    primary_key=True, autoincrement=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    actor_uid: Mapped[str] = mapped_column(String(64), default="unknown", index=True)
    actor_role: Mapped[str] = mapped_column(String(32), default="unknown")
    action: Mapped[str] = mapped_column(String(32), default="PHI_ACCESS", index=True)
    resource: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    endpoint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source_ip: Mapped[str | None] = mapped_column(String(64), nullable=True)

    __table_args__ = (Index("ix_audit_logs_actor_ts", "actor_uid", "ts"),)


class AlertRule(Base):
    """X4 알림 라우팅 규칙 — type glob × severity 매칭 → 채널·에스컬레이션·뮤트·dedup. 비PHI."""
    __tablename__ = "alert_rules"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(80))
    enabled: Mapped[bool] = mapped_column(default=True)
    match_type: Mapped[str] = mapped_column(String(64), default="*")       # 알림 type glob (patient_*|*)
    match_severity: Mapped[str] = mapped_column(String(16), default="*")   # high|medium|*
    channels: Mapped[list | None] = mapped_column(JSON, default=list)      # [채널명…]
    escalate_after_min: Mapped[int | None] = mapped_column(nullable=True)
    escalate_channels: Mapped[list | None] = mapped_column(JSON, nullable=True)
    dedup_window_min: Mapped[int] = mapped_column(default=30)
    quiet_hours: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # {tz,ranges:[["22:00","07:00"]],except_severity:[…]}
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


class AlertChannel(Base):
    """알림 채널 정의 — target은 .env 비밀 참조키(실 URL은 .env, DB엔 참조키만)."""
    __tablename__ = "alert_channels"

    name: Mapped[str] = mapped_column(String(64), primary_key=True)
    kind: Mapped[str] = mapped_column(String(24), default="apprise_url")   # apprise_url|webhook
    target: Mapped[str] = mapped_column(String(128))                       # .env 참조키 (예: TWIN_CH_SLACK)
    enabled: Mapped[bool] = mapped_column(default=True)


class AlertDispatch(Base):
    """알림 발송 이력 (감사) — 비PHI(키·유형만, URL 미기록)."""
    __tablename__ = "alert_dispatches"

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"),
                                    primary_key=True, autoincrement=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    alert_key: Mapped[str] = mapped_column(String(64), index=True)
    alert_type: Mapped[str] = mapped_column(String(40))
    severity: Mapped[str] = mapped_column(String(16))
    rule_name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    channels: Mapped[list | None] = mapped_column(JSON, nullable=True)
    result: Mapped[str] = mapped_column(String(16), default="sent")        # sent|muted|deduped|failed
    escalated: Mapped[bool] = mapped_column(default=False)


class SimScenario(Base):
    """X6 시나리오 라이브러리 — 명명 저장(params), 결과는 SimJob 참조."""
    __tablename__ = "sim_scenarios"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(120))
    scenario_type: Mapped[str] = mapped_column(String(64))
    params: Mapped[dict] = mapped_column(JSON, default=dict)
    last_job_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class SimJob(Base):
    __tablename__ = "sim_jobs"

    job_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    tenant_id: Mapped[str] = mapped_column(String(64), default="hospital-run")
    scenario_type: Mapped[str] = mapped_column(String(64))  # bed_capacity | er_staffing | ...
    params: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(16), default="queued", index=True)  # queued|running|done|failed
    progress: Mapped[int] = mapped_column(default=0)
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)
