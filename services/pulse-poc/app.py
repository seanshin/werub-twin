"""Pulse Physiology Engine — POC 마이크로서비스 (트윈 organ-twin 격상 평가용).

(c) 경로: 공식 `kitware/pulse` 이미지를 베이스로 얇은 FastAPI 래퍼.
트윈 본체는 HTTP로만 소비(C++ 의존성 0). 신뢰경계: 호스트에서 127.0.0.1 바인딩으로만 발행.
무상태 PoC — 요청마다 엔진 생성·사전안정화 state 즉시 로드·개입 적용·vitals 궤적 반환. PHI 비영속.

지원 개입(시간차 `at_s` 가능):
  hemorrhage  — 출혈(SEHemorrhage, compartment·severity)
  fluid       — 수액소생(SESubstanceCompoundInfusion, Saline·rate·bag)
  pneumonia   — 폐렴악화=감염성 악화(SEPneumoniaExacerbation, 양폐 severity)
                ※ Pulse 4.3.1엔 sepsis 직접 액션 부재 → 폐렴악화로 대체(감염성 호흡 악화 구동).
"""
from __future__ import annotations

import os

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from pulse.cdm.engine import SEDataRequest, SEDataRequestManager
from pulse.cdm.patient_actions import (
    SEHemorrhage,
    SEPneumoniaExacerbation,
    SESubstanceCompoundInfusion,
    eHemorrhage_Compartment,
)
from pulse.cdm.physiology import eLungCompartment  # patient_actions 이후 import(순환 회피)
from pulse.cdm.scalars import (
    FrequencyUnit,
    PressureUnit,
    VolumePerTimeUnit,
    VolumeUnit,
)
from pulse.engine.PulseEngine import PulseEngine, hash as pulse_hash, version as pulse_version

STATES_DIR = "/pulse/bin/states"

# pull_data 결과 순서(첫 컬럼 SimTime 뒤)에 대응하는 vitals 정의
VITALS: list[tuple[str, object]] = [
    ("HeartRate", FrequencyUnit.Per_min),
    ("MeanArterialPressure", PressureUnit.mmHg),
    ("SystolicArterialPressure", PressureUnit.mmHg),
    ("DiastolicArterialPressure", PressureUnit.mmHg),
    ("RespirationRate", FrequencyUnit.Per_min),
    ("OxygenSaturation", None),
    ("CardiacOutput", VolumePerTimeUnit.L_Per_min),
    ("BloodVolume", VolumeUnit.mL),
]

app = FastAPI(title="Pulse Physiology POC", version="0.3")


def _build_mgr() -> SEDataRequestManager:
    reqs = []
    for name, unit in VITALS:
        if unit is None:
            reqs.append(SEDataRequest.create_physiology_request(name))
        else:
            reqs.append(SEDataRequest.create_physiology_request(name, unit=unit))
    return SEDataRequestManager(reqs)


class Action(BaseModel):
    type: str                        # hemorrhage | fluid | pneumonia
    at_s: float = 0.0                # 적용 시점(sim 초). 시간차 개입(예: 수액소생) 지원
    severity: float = 0.5            # 0..1 (hemorrhage·pneumonia)
    compartment: str = "RightLeg"    # hemorrhage: eHemorrhage_Compartment 멤버명
    compound: str = "Saline"         # fluid: 화합물명(Saline·Blood·PackedRBC)
    rate_ml_min: float = 250.0       # fluid: 주입 속도
    bag_volume_ml: float = 1000.0    # fluid: 백 용량


class SimRequest(BaseModel):
    state: str = "StandardMale"      # 사전안정화 state 이름(@0s 생략)
    duration_s: float = 120.0
    sample_s: float = 30.0
    actions: list[Action] = []


def _apply_action(pulse: PulseEngine, a: Action) -> None:
    if a.type == "hemorrhage":
        comp = getattr(eHemorrhage_Compartment, a.compartment, None)
        if comp is None:
            raise HTTPException(400, f"unknown hemorrhage compartment '{a.compartment}'")
        h = SEHemorrhage()
        h.set_compartment(comp)
        h.get_severity().set_value(max(0.0, min(1.0, a.severity)))
        pulse.process_action(h)
    elif a.type == "fluid":
        f = SESubstanceCompoundInfusion()
        f.set_compound(a.compound)
        f.get_rate().set_value(max(0.0, a.rate_ml_min), VolumePerTimeUnit.mL_Per_min)
        f.get_bag_volume().set_value(max(0.0, a.bag_volume_ml), VolumeUnit.mL)
        pulse.process_action(f)
    elif a.type == "pneumonia":
        sev = max(0.0, min(1.0, a.severity))
        n = SEPneumoniaExacerbation()
        n.get_severity(eLungCompartment.LeftLung).set_value(sev)
        n.get_severity(eLungCompartment.RightLung).set_value(sev)
        pulse.process_action(n)
    else:
        raise HTTPException(400, f"unsupported action type '{a.type}'")


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "engine": f"pulse-{pulse_version()}-{pulse_hash()[:8]}"}


@app.get("/states")
def states() -> list[str]:
    """로드 가능한 사전안정화 환자 state 목록."""
    suffix = "@0s.json"
    return sorted(f[: -len(suffix)] for f in os.listdir(STATES_DIR) if f.endswith(suffix))


@app.post("/simulate")
def simulate(req: SimRequest) -> dict:
    state_file = f"{STATES_DIR}/{req.state}@0s.json"
    if not os.path.isfile(state_file):
        raise HTTPException(404, f"unknown state '{req.state}'")
    if req.sample_s <= 0 or req.duration_s <= 0:
        raise HTTPException(400, "duration_s/sample_s must be > 0")

    pulse = PulseEngine()
    pulse.set_log_filename("")  # 로그 파일 비활성(PHI 비영속)
    mgr = _build_mgr()
    if not pulse.serialize_from_file(state_file, mgr):
        raise HTTPException(500, f"failed to load state '{req.state}'")

    def snapshot() -> dict:
        d = pulse.pull_data()
        out = {"t_s": round(d[0], 1)}
        for i, (name, _unit) in enumerate(VITALS):
            out[name] = round(d[i + 1], 3)
        return out

    # 시간차 개입: at_s 순으로 정렬, 표본 간격으로 전진하며 도래한 액션 적용
    pending = sorted(req.actions, key=lambda a: a.at_s)
    idx = 0

    def apply_due(now: float) -> None:
        nonlocal idx
        while idx < len(pending) and pending[idx].at_s <= now + 1e-6:
            _apply_action(pulse, pending[idx])
            idx += 1

    apply_due(0.0)               # t=0 개입
    traj = [snapshot()]
    steps = int(round(req.duration_s / req.sample_s))
    for _ in range(steps):
        pulse.advance_time_s(req.sample_s)
        apply_due(pulse.pull_data()[0])
        traj.append(snapshot())

    return {
        "engine": f"pulse-{pulse_version()}",
        "state": req.state,
        "actions": [a.model_dump() for a in req.actions],
        "trajectory": traj,
    }
