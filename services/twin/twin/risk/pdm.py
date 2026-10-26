"""예지보전(PdM) 위험도 — 룰 기반 1차 (Design §4).

신호: 점검 기한초과/임박, 정비주기 경과, 고장이력, 비정상 상태.
순수 함수(테스트 용이). AI 장비모델 확보 시 이 인터페이스를 대체/보강.
"""
from __future__ import annotations

from datetime import datetime


def score(
    *,
    status: str | None,
    next_inspection: datetime | None,
    last_maintenance_at: datetime | None,
    maintenance_count: int = 0,
    failure_count: int = 0,
    now: datetime,
    maint_interval_days: int = 180,
    inspection_soon_days: int = 14,
    failure_rate_weight: float = 0.2,
    usage_hours: float = 0.0,
    usage_sessions: int = 0,
    usage_weight: float = 0.0,
    usage_ref_hours: float = 2000.0,
) -> dict:
    """riskScore(0~1)·riskLevel·overdueInspection·failureRate·usageIntensity 반환.

    X8 정밀화: 절대 고장수(건당 0.05)에 더해 **고장률**(failure/maintenance)을 가중 —
    동일 고장수라도 정비 빈도 대비 고장이 잦은 기기를 상향(투명·비ML).
    #5 사용강도: HIS usageSummary(누적 사용시간) 노출 시 마모성 위험 가중 —
    usage_ref_hours에서 full weight(상한 usage_weight). 데이터 부재(sessions=0)면 무영향(현행).
    """
    risk = 0.0
    overdue = False

    # 점검 기한
    if next_inspection is not None:
        if next_inspection < now:
            risk += 0.5
            overdue = True
        elif (next_inspection - now).days <= inspection_soon_days:
            risk += 0.2
    else:
        risk += 0.1  # 점검일 미상

    # 정비 경과 (주기 초과분 비례, 상한 0.3)
    if last_maintenance_at is not None:
        days = (now - last_maintenance_at).days
        if days > maint_interval_days:
            risk += min(0.3, (days - maint_interval_days) / maint_interval_days * 0.3)
    else:
        risk += 0.15  # 정비이력 없음

    # 고장 이력 (건당 0.05, 상한 0.2)
    risk += min(0.2, max(0, failure_count) * 0.05)

    # X8: 고장률 가중 (failure/maintenance, 상한 failure_rate_weight) — 잦은 고장 기기 상향
    fc = max(0, failure_count)
    mc = max(1, maintenance_count)
    failure_rate = round(fc / mc, 3)
    risk += min(failure_rate_weight, failure_rate * failure_rate_weight)

    # #5 사용강도 가중 (HIS usageSummary 누적시간) — 데이터 있을 때만(sessions>0). 마모성 위험.
    usage_intensity = None
    if usage_sessions > 0 and usage_ref_hours > 0:
        usage_intensity = round(min(1.0, max(0.0, usage_hours) / usage_ref_hours), 3)
        risk += min(usage_weight, usage_intensity * usage_weight)

    # 비정상 상태는 강제 상향
    if status in ("BROKEN", "OUT_OF_SERVICE", "RETIRED"):
        risk = max(risk, 0.9)

    risk = round(min(1.0, risk), 3)
    level = "high" if risk >= 0.6 else "medium" if risk >= 0.3 else "low"
    return {"riskScore": risk, "riskLevel": level, "overdueInspection": overdue,
            "failureRate": failure_rate, "usageIntensity": usage_intensity}
