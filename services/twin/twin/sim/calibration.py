"""HIS 실데이터 → DES 파라미터 캘리브레이션 (GAP G1 완성).

기존 simulator(정적 데모)와 달리, 현재 병상 수·도착률·재원시간을 HIS에서 산출해
What-if 시뮬레이션의 baseline으로 사용한다. 실패 시 기본값 폴백(비치명적).

HIS 응답 구조(실측):
  beds/status        -> {total, byStatus:[{status,_count}]}
  admission_trends   -> {totalAdmissions, avgStayDays, dailyTrends:[{date, admissions}]}
  active_admissions  -> [{admitDate, ...}]
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from ..clients.his import HISClient

log = logging.getLogger("twin.calibration")


def _arrival_per_hour(trends: dict) -> float | None:
    daily = trends.get("dailyTrends") or []
    dates = sorted(d["date"] for d in daily if d.get("date"))
    total = sum(int(d.get("admissions", 0)) for d in daily) or int(trends.get("totalAdmissions", 0) or 0)
    if total <= 0 or not dates:
        return None
    if len(dates) >= 2:
        span = (datetime.fromisoformat(dates[-1]) - datetime.fromisoformat(dates[0])).days + 1
    else:
        span = 1
    return total / max(span, 1) / 24.0


def _los_hours(trends: dict, his: HISClient) -> float | None:
    avg_days = trends.get("avgStayDays")
    if isinstance(avg_days, (int, float)) and avg_days > 0:
        return float(avg_days) * 24.0
    # 폴백: 현재 입원환자의 평균 현재 재원시간(admitDate 기준)
    try:
        adm = his.active_admissions()
        now = datetime.now(timezone.utc)
        los: list[float] = []
        for a in adm if isinstance(adm, list) else []:
            raw = a.get("admitDate") or a.get("admittedAt")
            if raw:
                t = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
                if t.tzinfo is None:
                    t = t.replace(tzinfo=timezone.utc)  # naive → UTC (비교 TypeError 방지)
                los.append((now - t).total_seconds() / 3600.0)
        if los:
            return sum(los) / len(los)
    except Exception:  # noqa: BLE001
        pass
    return None


def calibrate(scenario_type: str) -> tuple[dict, dict]:
    """HIS에서 DES 파라미터를 산출. (params, meta) 반환. 실패 항목은 기본값 폴백."""
    his = HISClient()
    params: dict = {}
    meta: dict = {"source": "HIS", "derived": {}, "defaulted": []}

    # ER 시나리오: 응급실 실데이터 → 도착률/서비스시간
    if scenario_type == "er_staffing":
        try:
            an = his.emergency_analytics() or {}
            st = his.emergency_stats() or {}
            avg = an.get("avgTreatmentTime")
            if avg:
                params["er_service_min_mean"] = float(avg)
                meta["derived"]["er_service_min_mean"] = float(avg)
            else:
                meta["defaulted"].append("er_service_min_mean")
            total = st.get("total") or an.get("totalPatients")
            if total:
                rate = round(float(total) / 12.0, 3)  # 12시간 시프트 가정
                params["er_arrival_per_hour"] = rate
                meta["derived"]["er_arrival_per_hour"] = rate
                meta["derived"]["er_total_window"] = total
            else:
                meta["defaulted"].append("er_arrival_per_hour")
        except Exception as e:  # noqa: BLE001
            log.warning("ER 캘리브레이션 실패: %s", e)
            meta["defaulted"] += ["er_service_min_mean", "er_arrival_per_hour"]
        return params, meta

    # 병상 수
    try:
        st = his.bed_status()
        total = st.get("total") if isinstance(st, dict) else None
        if total:
            params["num_beds"] = int(total)
            meta["derived"]["num_beds"] = int(total)
        else:
            meta["defaulted"].append("num_beds")
    except Exception as e:  # noqa: BLE001
        log.warning("num_beds 캘리브레이션 실패: %s", e)
        meta["defaulted"].append("num_beds")

    # 도착률 / 재원시간
    try:
        trends = his.admission_trends()
        rate = _arrival_per_hour(trends)
        if rate and rate > 0:
            params["arrival_per_hour"] = round(rate, 4)
            meta["derived"]["arrival_per_hour"] = round(rate, 4)
            meta["derived"]["arrival_per_day"] = round(rate * 24, 3)
        else:
            meta["defaulted"].append("arrival_per_hour")
        los = _los_hours(trends, his)
        if los and los > 0:
            params["los_hours_mean"] = round(los, 1)
            meta["derived"]["los_hours_mean"] = round(los, 1)
        else:
            meta["defaulted"].append("los_hours_mean")
    except Exception as e:  # noqa: BLE001
        log.warning("도착률/재원 캘리브레이션 실패: %s", e)
        meta["defaulted"] += ["arrival_per_hour", "los_hours_mean"]

    return params, meta
