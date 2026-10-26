"""ICU/ER/OR 운영 확장 인제스트.

- ICU 병상 → icu_bed 트윈, OR 룸 → or_room 트윈
- ICU/ER/OR 집계 + NEWS2 고위험 → ops-summary 트윈 1개(KPI·알림 소스)
★ PHI(환자명·주호소) 미저장 — 식별자(admissionId/bedNumber)·집계·파생만.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from ..clients.his import HISClient
from ..db import SessionLocal
from ..models import Twin, TwinState

log = logging.getLogger("twin.ingest.ops")


def _as_list(d) -> list:
    if isinstance(d, list):
        return d
    if isinstance(d, dict):
        for k in ("items", "data", "list", "results"):
            if isinstance(d.get(k), list):
                return d[k]
    return []


def _upsert(db, twin_id, twin_type, model, name, state, now):
    t = db.get(Twin, twin_id)
    if t is None:
        t = Twin(twin_id=twin_id, twin_type=twin_type, model=model, name=name,
                 current_state=state, data_sources=["HIS"], relations=[])
        db.add(t)
    else:
        t.current_state = state
        t.name = name or t.name
        t.updated_at = now
    db.add(TwinState(twin_id=twin_id, state=state))


def _news2_high(news2: list) -> list:
    """NEWS2 HIGH만 비PHI(식별자/점수)로 추출 — 환자명 등 PHI 제외."""
    return [{"admissionId": a.get("admissionId"), "bed": a.get("bedNumber"),
             "score": a.get("news2Score"), "risk": a.get("riskLevel")}
            for a in news2 if isinstance(a, dict) and str(a.get("riskLevel", "")).upper() == "HIGH"]


def _safe(fn, default):
    try:
        return fn()
    except Exception as e:  # noqa: BLE001
        log.warning("HIS 조회 실패(%s): %s", getattr(fn, "__name__", "?"), str(e)[:80])
        return default


def ingest_ops() -> dict:
    his = HISClient()
    now = datetime.now(timezone.utc)
    n = 0
    with SessionLocal() as db:
        # ICU 병상 → icu_bed 트윈 (비PHI)
        for b in _as_list(_safe(his.icu_beds, [])):
            if not isinstance(b, dict) or not b.get("id"):
                continue
            adm = (b.get("admissions") or [{}])
            state = {"status": b.get("status"), "unit": b.get("unitName"),
                     "bed": b.get("bedNumber"),
                     "patientRef": (adm[0].get("patientId") if adm and isinstance(adm[0], dict) else None)}
            _upsert(db, f"icu-{b['id']}", "icu_bed", "icu-bed.v1",
                    f"{b.get('unitName','ICU')}-{b.get('bedNumber','')}", state, now)
            n += 1

        # OR 룸 → or_room 트윈
        rooms = _as_list(_safe(his.surgery_rooms, []))
        for r in rooms:
            if not isinstance(r, dict) or not r.get("id"):
                continue
            state = {"name": r.get("name"), "roomType": r.get("roomType"), "floor": r.get("floor"),
                     "isActive": r.get("isActive"),
                     "scheduled": (r.get("_count") or {}).get("schedules", 0)}
            _upsert(db, f"or-{r['id']}", "or_room", "or-room.v1", r.get("name"), state, now)
            n += 1

        # 병상 점유 집계 (S1, X1 예측 시리즈 원천) — facility 트윈은 직전 ingest_beds()가 갱신
        from sqlalchemy import select
        beds_rows = db.execute(select(Twin).where(Twin.twin_type == "facility")).scalars().all()
        bed_total = len(beds_rows)
        bed_occ = sum(1 for b in beds_rows
                      if str((b.current_state or {}).get("status", "")).upper() == "OCCUPIED")

        # 집계 + NEWS2 고위험 → ops-summary
        icu_d = _safe(his.icu_dashboard, {}) or {}
        er_s = _safe(his.emergency_stats, {}) or {}
        er_a = _safe(his.emergency_analytics, {}) or {}
        news2 = _as_list(_safe(his.icu_news2, []))
        sched = _as_list(_safe(his.surgery_schedule, []))
        news2_high = _news2_high(news2)
        or_total = len(rooms)
        or_active = sum(1 for r in rooms if isinstance(r, dict) and r.get("isActive"))
        or_scheduled = sum((r.get("_count") or {}).get("schedules", 0) for r in rooms if isinstance(r, dict)) or len(sched)
        summary = {
            "beds": {"total": bed_total, "occupied": bed_occ,
                     "occupancyRate": round(bed_occ / bed_total, 4) if bed_total else 0.0},
            "icu": {"total": icu_d.get("totalBeds"), "occupied": icu_d.get("occupied"),
                    "occupancyRate": icu_d.get("occupancyRate"), "ventilator": icu_d.get("ventilatorCount"),
                    "severity": icu_d.get("severityCounts")},
            "er": {"current": er_s.get("current"), "total": er_s.get("total"), "byLevel": er_s.get("byLevel"),
                   "avgWait": er_a.get("avgWaitingTime"), "avgTreat": er_a.get("avgTreatmentTime"),
                   "byDisposition": er_a.get("byDisposition")},
            "or": {"rooms": or_total, "active": or_active, "scheduled": or_scheduled},
            "news2_high": news2_high,
            "lastComputedAt": now.isoformat(),
        }
        _upsert(db, "ops-summary", "ops", "ops.v1", "ICU/ER/OR 집계", summary, now)
        n += 1
        db.commit()
    log.info("운영확장 인제스트 %d건 (icu_bed/or_room/ops-summary)", n)
    return {"ok": True, "count": n}
