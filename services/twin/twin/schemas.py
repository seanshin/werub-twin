"""API 입출력 스키마 (Design §4.4 응답 규약)."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class TwinOut(BaseModel):
    twin_id: str
    twin_type: str
    tenant_id: str
    model: str
    name: str | None = None
    relations: list[Any] = []
    current_state: dict[str, Any] = {}
    data_sources: list[Any] = []
    updated_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class TwinStateOut(BaseModel):
    ts: datetime
    state: dict[str, Any]

    model_config = ConfigDict(from_attributes=True)


class SimCreate(BaseModel):
    scenario_type: str = Field(examples=["bed_capacity", "er_staffing"])
    params: dict[str, Any] = Field(
        default_factory=dict,
        examples=[{"add_beds": 10, "ward": "3F", "horizon_hours": 168}],
    )


class OrganSim(BaseModel):
    model: str = Field(default="cardiovascular", examples=["cardiovascular", "cardiac_ap"])
    params: dict[str, Any] = Field(default_factory=dict, examples=[{"hr": 80, "R": 1.2}])
    whatif: dict[str, Any] | None = Field(default=None, examples=[{"R": 1.8}])


class SimJobOut(BaseModel):
    job_id: str
    scenario_type: str
    status: str
    progress: int
    params: dict[str, Any] = {}
    result: dict[str, Any] | None = None
    error: str | None = None

    model_config = ConfigDict(from_attributes=True)


class Envelope(BaseModel):
    """표준 성공 응답 {data, meta}."""

    data: Any
    meta: dict[str, Any] = {}
