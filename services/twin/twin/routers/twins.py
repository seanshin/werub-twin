"""트윈 레지스트리/상태 API (Design §4.4)."""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Twin, TwinState
from ..schemas import TwinOut, TwinStateOut

router = APIRouter(prefix="/api/v1/twins", tags=["twins"])


@router.get("")
def list_twins(
    type: str | None = Query(default=None),
    ward: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> dict:
    stmt = select(Twin)
    count_stmt = select(func.count()).select_from(Twin)
    if type:
        stmt = stmt.where(Twin.twin_type == type)
        count_stmt = count_stmt.where(Twin.twin_type == type)
    rows = db.execute(stmt.offset((page - 1) * size).limit(size)).scalars().all()
    if ward:
        rows = [r for r in rows if (r.current_state or {}).get("ward") == ward]
    total = db.execute(count_stmt).scalar_one()  # 타입필터 반영
    return {
        "data": [TwinOut.model_validate(r).model_dump() for r in rows],
        "meta": {"page": page, "size": size, "total": total},
    }


@router.get("/{twin_id}")
def get_twin(twin_id: str, db: Session = Depends(get_db)) -> dict:
    t = db.get(Twin, twin_id)
    if not t:
        raise HTTPException(status_code=404, detail={"error": {"code": "TWIN_NOT_FOUND", "message": twin_id}})
    return {"data": TwinOut.model_validate(t).model_dump(), "meta": {}}


@router.get("/{twin_id}/state")
def get_twin_state(
    twin_id: str,
    frm: datetime | None = Query(default=None, alias="from"),
    to: datetime | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=2000),
    db: Session = Depends(get_db),
) -> dict:
    stmt = select(TwinState).where(TwinState.twin_id == twin_id)
    if frm:
        stmt = stmt.where(TwinState.ts >= frm)
    if to:
        stmt = stmt.where(TwinState.ts <= to)
    stmt = stmt.order_by(TwinState.ts.desc()).limit(limit)
    rows = db.execute(stmt).scalars().all()
    return {
        "data": [TwinStateOut.model_validate(r).model_dump() for r in rows],
        "meta": {"twin_id": twin_id, "count": len(rows)},
    }
