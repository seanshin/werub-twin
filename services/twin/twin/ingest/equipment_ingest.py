"""HIS equipment → device 트윈 인제스트 + PdM 위험도 (Phase 2).

GET /equipment(목록) + /equipment/{id}(maintenanceLogs 포함) → device 트윈 upsert.
실 스키마: status, nextInspection, maintenanceLogs[], category, location, name, assetNumber.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from ..config import settings
from ..clients.his import HISClient
from ..db import SessionLocal
from ..models import Twin, TwinState
from ..risk import pdm

log = logging.getLogger("twin.ingest.equipment")

_FAILURE_HINTS = ("고장", "수리", "repair", "breakdown", "failure", "fault", "교체")
_DATE_KEYS = ("performedAt", "performedDate", "date", "createdAt", "completedAt")
_TYPE_KEYS = ("type", "logType", "category", "kind")


def _as_list(data) -> list:
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for k in ("items", "equipment", "list", "data", "results"):
            if isinstance(data.get(k), list):
                return data[k]
    return []


def _parse_dt(raw) -> datetime | None:
    if not raw:
        return None
    try:
        d = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)  # naive → UTC (비교 TypeError 방지)
    except Exception:  # noqa: BLE001
        return None


def _maintenance_summary(logs: list) -> tuple[datetime | None, int]:
    """정비이력 → (마지막 정비일, 고장성 건수)."""
    last: datetime | None = None
    failures = 0
    for lg in logs if isinstance(logs, list) else []:
        if not isinstance(lg, dict):
            continue
        dt = None
        for k in _DATE_KEYS:
            dt = _parse_dt(lg.get(k))
            if dt:
                break
        if dt and (last is None or dt > last):
            last = dt
        text = " ".join(str(lg.get(k, "")) for k in (*_TYPE_KEYS, "description", "note", "title")).lower()
        if any(h in text for h in _FAILURE_HINTS):
            failures += 1
    return last, failures


def ingest_equipment() -> dict:
    his = HISClient()
    count = 0
    try:
        items = _as_list(his.list_equipment())
    except Exception as e:  # noqa: BLE001
        log.warning("HIS equipment 조회 실패: %s", e)
        return {"ok": False, "error": str(e), "count": 0}

    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        for e in items:
            if not isinstance(e, dict):
                continue
            eid = str(e.get("id") or e.get("equipmentId") or "")
            if not eid:
                continue
            # 상세 조회 — 목록에 logs 또는 usageSummary 없으면(목록은 usageSummary 미포함, #5).
            logs = e.get("maintenanceLogs")
            detail = e
            if logs is None or e.get("usageSummary") is None:
                try:
                    detail = his.equipment_detail(eid) or e
                except Exception:  # noqa: BLE001
                    detail = e
                if logs is None:
                    logs = detail.get("maintenanceLogs") or []
            last_maint, failures = _maintenance_summary(logs)
            next_insp = _parse_dt(detail.get("nextInspection"))
            # #5 사용강도 — HIS usageSummary(노출 시). 부재/구버전이면 빈 dict → 무영향.
            usage = detail.get("usageSummary") if isinstance(detail.get("usageSummary"), dict) else {}

            risk = pdm.score(
                status=detail.get("status"),
                next_inspection=next_insp,
                last_maintenance_at=last_maint,
                maintenance_count=len(logs) if isinstance(logs, list) else 0,
                failure_count=failures,
                now=now,
                maint_interval_days=settings.pdm_maint_interval_days,
                inspection_soon_days=settings.pdm_inspection_soon_days,
                failure_rate_weight=settings.pdm_failure_rate_weight,
                usage_hours=float(usage.get("totalHours") or 0),
                usage_sessions=int(usage.get("sessions") or 0),
                usage_weight=settings.pdm_usage_weight,
                usage_ref_hours=settings.pdm_usage_ref_hours,
            )
            state = {
                "status": detail.get("status") or "UNKNOWN",
                "category": detail.get("category"),
                "location": detail.get("location"),
                "name": detail.get("name"),
                "assetNumber": detail.get("assetNumber"),
                "nextInspectionDue": next_insp.isoformat() if next_insp else None,
                "lastMaintenanceAt": last_maint.isoformat() if last_maint else None,
                "maintenanceCount": len(logs) if isinstance(logs, list) else 0,
                "failureCount": failures,
                # #5 실가동 데이터(HIS usageSummary) — 노출 시 채워짐, 부재면 None/0
                "usageHours": usage.get("totalHours"),
                "usageSessions": usage.get("sessions"),
                "usagePatientCount": usage.get("totalPatientCount"),
                "usageLastUsed": usage.get("lastUsedDate"),
                "usageByDepartment": usage.get("byDepartment") or [],
                **risk,
            }
            twin_id = f"device-{eid}"
            twin = db.get(Twin, twin_id)
            if twin is None:
                twin = Twin(twin_id=twin_id, twin_type="device", model="device.v1",
                            name=detail.get("name") or twin_id, current_state=state,
                            data_sources=["HIS"], relations=[])
                db.add(twin)
            else:
                twin.current_state = state
                twin.name = detail.get("name") or twin.name
                twin.updated_at = now
            db.add(TwinState(twin_id=twin_id, state=state))
            count += 1
        db.commit()
    log.info("기기 트윈 동기화 %d건", count)
    return {"ok": True, "count": count}
