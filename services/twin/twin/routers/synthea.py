"""Synthea 종단 합성 코호트 — P5-1 시계열 위험 궤적 검증.

★ 비PHI 합성 데이터(MITRE Synthea). HIS 실데이터의 '과거 시계열 부재'를 보완 —
   수년치 랩(HbA1c/Cr/지질)을 시점별로 추출 → 각 시점 위험 투영 → 궤적(trajectory).
"""
from __future__ import annotations

import glob
import json
import logging
import os

from fastapi import APIRouter, HTTPException

from ..risk import clinical

router = APIRouter(prefix="/api/v1/synthea", tags=["synthea"])
log = logging.getLogger("twin.synthea")

_DIR = "/app/data/synthea/output/fhir"
# LOINC 코드 → 위험인자
_LOINC = {"4548-4": "hba1c", "2160-0": "creatinine", "2093-3": "total_chol",
          "2085-9": "hdl", "18262-6": "ldl", "8480-6": "sbp"}


def _bundles() -> list[str]:
    files = sorted(glob.glob(os.path.join(_DIR, "*.json")))
    return [f for f in files if not os.path.basename(f).startswith(("hospital", "practitioner"))]


def _patient_meta(bundle: dict) -> dict:
    for e in bundle.get("entry", []):
        r = e.get("resource", {})
        if r.get("resourceType") == "Patient":
            nm = (r.get("name") or [{}])[0]
            return {"id": r.get("id"),
                    "name": f"{' '.join(nm.get('given', []))} {nm.get('family', '')}".strip(),
                    "gender": r.get("gender"), "birthDate": r.get("birthDate")}
    return {}


@router.get("/patients")
def list_patients() -> dict:
    out = []
    for f in _bundles():
        try:
            with open(f) as fh:
                b = json.load(fh)
            m = _patient_meta(b)
            if m:
                m["file"] = os.path.basename(f)
                out.append(m)
        except Exception:  # noqa: BLE001
            continue
    return {"data": out, "meta": {"count": len(out), "source": "Synthea 합성(비PHI)"}}


# 심혈관 이벤트 SNOMED(Synthea) — MI/관상동맥/뇌졸중
_CV_SNOMED = {"22298006", "401303003", "401314000", "57054005", "230690007", "266257000"}
_CV_KW = ("infarction", "coronary heart", "stroke", "cerebrovascular", "cardiac arrest")


def _is_cv(cond: dict) -> bool:
    for c in (cond.get("code", {}).get("coding") or []):
        if c.get("code") in _CV_SNOMED:
            return True
        d = (c.get("display") or "").lower()
        if any(k in d for k in _CV_KW):
            return True
    return False


@router.get("/backtest")
def backtest() -> dict:
    """ASCVD 구현 검증(백테스트): 초기 시점 예측 vs 이후 심혈관 이벤트(Synthea Condition).
    ★합성·소규모 — 구현 정합 검증이며 임상 검증 아님."""
    from ..risk.clinical_pce import ascvd_pce_10yr
    buckets = {"low": [0, 0], "borderline": [0, 0], "intermediate": [0, 0], "high": [0, 0]}  # [n, events]
    evaluated = 0
    for fpath in _bundles():
        try:
            b = json.load(open(fpath))
        except Exception:  # noqa: BLE001
            continue
        meta = _patient_meta(b)
        byear = int((meta.get("birthDate") or "1970")[:4])
        labs: dict[str, dict] = {}
        events = []
        for e in b.get("entry", []):
            r = e.get("resource", {})
            rt = r.get("resourceType")
            if rt == "Observation":
                dt = (r.get("effectiveDateTime") or "")[:10]
                for c in (r.get("code", {}).get("coding") or []):
                    k = _LOINC.get(c.get("code"))
                    if k and r.get("valueQuantity", {}).get("value") is not None:
                        labs.setdefault(dt, {})[k] = r["valueQuantity"]["value"]
            elif rt == "Condition" and _is_cv(r):
                onset = (r.get("onsetDateTime") or r.get("recordedDate") or "")[:10]
                if onset:
                    events.append(onset)
        # 초기 시점(TC·HDL 보유, 연령≥40)에서 예측
        pred = None
        for dt in sorted(labs):
            lb = labs[dt]
            age = int(dt[:4]) - byear
            if age >= 40 and lb.get("total_chol") and lb.get("hdl"):
                risk = ascvd_pce_10yr(age=age, sex=meta.get("gender", "U"),
                                      total_chol=lb["total_chol"], hdl=lb["hdl"],
                                      sbp=lb.get("sbp") or 120,
                                      diabetes=bool(lb.get("hba1c") and lb["hba1c"] >= 6.5))
                if risk is not None:
                    pred = (dt, risk)
                    break
        if not pred:
            continue
        evaluated += 1
        pred_date, risk = pred
        observed = any(ev > pred_date for ev in events)  # 예측 이후 CV 이벤트
        cat = "high" if risk >= 20 else "intermediate" if risk >= 7.5 else "borderline" if risk >= 5 else "low"
        buckets[cat][0] += 1
        buckets[cat][1] += 1 if observed else 0
    calib = [{"bucket": k, "n": v[0], "events": v[1],
              "observedRate": round(v[1] / v[0], 3) if v[0] else None} for k, v in buckets.items()]
    return {"data": {"calibration": calib, "evaluated": evaluated},
            "meta": {"note": "Synthea 합성·소규모 — ASCVD 구현 정합 검증(임상 검증 아님)",
                     "method": "초기시점 ASCVD 예측 vs 이후 심혈관 Condition(SNOMED/키워드)"}}


@router.get("/patients/{file}/trajectory")
def trajectory(file: str) -> dict:
    """환자 번들의 랩 시계열 → 시점별 위험 투영 궤적."""
    path = os.path.join(_DIR, os.path.basename(file))
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail={"error": {"code": "NOT_FOUND", "message": "번들 없음"}})
    with open(path) as fh:
        b = json.load(fh)
    meta = _patient_meta(b)
    by_date: dict[str, dict] = {}
    for e in b.get("entry", []):
        r = e.get("resource", {})
        if r.get("resourceType") != "Observation":
            continue
        dt = (r.get("effectiveDateTime") or "")[:10]
        if not dt:
            continue
        for c in (r.get("code", {}).get("coding") or []):
            f = _LOINC.get(c.get("code"))
            if f and r.get("valueQuantity", {}).get("value") is not None:
                by_date.setdefault(dt, {})[f] = r["valueQuantity"]["value"]
    byear = int((meta.get("birthDate") or "1970")[:4])
    traj = []
    for dt in sorted(by_date):
        labs = by_date[dt]
        age = int(dt[:4]) - byear
        rp = clinical.project(age=age, sex=meta.get("gender", "U"),
                              creatinine=labs.get("creatinine"), hba1c=labs.get("hba1c"),
                              ldl=labs.get("ldl"), hdl=labs.get("hdl"),
                              total_chol=labs.get("total_chol"), sbp=labs.get("sbp"),
                              diabetes=bool(labs.get("hba1c") and labs["hba1c"] >= 6.5))
        traj.append({"date": dt, "age": age, "hba1c": labs.get("hba1c"),
                     "egfr": rp.get("egfr"), "ascvd": rp.get("ascvd10yrPct"),
                     "riskIndex": rp.get("riskIndex"), "riskLevel": rp.get("riskLevel")})
    return {"data": {"patient": meta, "points": traj},
            "meta": {"count": len(traj), "source": "Synthea 종단(비PHI) · P5-1 시계열 검증"}}
