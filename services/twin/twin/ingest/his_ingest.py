"""HIS → 트윈 상태 인제스천.

HIS 병상/병동 데이터를 폴링하여 facility 트윈(병상/병동)을 upsert하고
상태 시계열을 적재. (Design §3.1 Canonical 변환의 경량 구현)

HIS 응답 스키마는 환경마다 다를 수 있으므로 방어적으로 매핑한다.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from ..clients.his import HISClient
from ..db import SessionLocal
from ..models import Twin, TwinState

log = logging.getLogger("twin.ingest")


def _as_list(data) -> list:
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for k in ("items", "beds", "list", "data", "results"):
            if isinstance(data.get(k), list):
                return data[k]
    return []


def _upsert_twin(db, twin_id: str, twin_type: str, name: str, state: dict, ward: str | None) -> None:
    twin = db.get(Twin, twin_id)
    relations = [{"rel": "located_in", "target": f"ward-{ward}"}] if ward else []
    if twin is None:
        twin = Twin(
            twin_id=twin_id, twin_type=twin_type, name=name,
            model="bed.v1" if twin_type == "facility" else "generic.v1",
            relations=relations, current_state=state, data_sources=["HIS"],
        )
        db.add(twin)
    else:
        twin.current_state = state
        twin.name = name or twin.name
        if relations:
            twin.relations = relations
        twin.updated_at = datetime.now(timezone.utc)
    db.add(TwinState(twin_id=twin_id, state=state))


def ingest_beds() -> dict:
    """병상 현황 → facility 트윈 동기화. 처리 건수 반환."""
    his = HISClient()
    count = 0
    try:
        beds = _as_list(his.list_beds())
    except Exception as e:  # noqa: BLE001
        log.warning("HIS 병상 조회 실패: %s", e)
        return {"ok": False, "error": str(e), "count": 0}

    with SessionLocal() as db:
        for b in beds:
            if not isinstance(b, dict):
                continue
            bid = str(b.get("id") or b.get("bedId") or b.get("bed_id") or "")
            if not bid:
                continue
            ward = b.get("wardId") or b.get("ward") or b.get("ward_id")
            room = b.get("roomNumber") or b.get("room_number")
            num = b.get("bedNumber") or b.get("bed_number")
            twin_id = f"bed-{bid}"
            state = {
                "status": (b.get("status") or "UNKNOWN"),
                "room": room,
                "bed": num,
                "ward": ward,
                "patientRef": b.get("patientId") or b.get("admissionId"),
            }
            name = f"{room or ''}-{num or ''}".strip("-") or twin_id
            _upsert_twin(db, twin_id, "facility", name, state, str(ward) if ward else None)
            count += 1
        db.commit()
    log.info("병상 트윈 동기화 %d건", count)
    return {"ok": True, "count": count}


def ingest_all() -> dict:
    return {"beds": ingest_beds()}
