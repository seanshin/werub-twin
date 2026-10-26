"""X5 운영 브리핑·시프트 요약 — 비PHI 집계 전용(환자 식별자·임상텍스트 미포함).

설계(platform-expansion-v2-p2 §2): 점유·ER·OR·알림·고위험수·악화추세·예측 요약을
운영 단위로 집계. 개별 SBAR(기존 기능)와 구분 — 여긴 병원 운영 스냅샷.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Twin, TwinState


def _avg_occupancy(db: Session, hours: int) -> float | None:
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    rows = db.execute(select(TwinState.state).where(
        TwinState.twin_id == "ops-summary", TwinState.ts >= since)).scalars().all()
    vals = [(s.get("beds") or {}).get("occupancyRate") for s in rows if s]
    vals = [v for v in vals if v is not None]
    return round(sum(vals) / len(vals), 4) if vals else None


def build_briefing(db: Session, window: str = "24h") -> dict:
    """비PHI 운영 브리핑 dict. window=24h|12h."""
    from .alerts import active_alerts, compute_summary
    from .forecast import cached_forecast
    from .risk.trajectory import patient_trajectories
    hours = 12 if window == "12h" else 24
    now = datetime.now(timezone.utc)
    summary = compute_summary(db)
    actives = active_alerts(db)
    # 병상 점유는 ops-summary beds 블록(S1) 우선 — compute_summary는 facility 트윈 카운트 기반
    ops = db.get(Twin, "ops-summary")
    ops_beds = ((ops.current_state or {}).get("beds") if ops else None) or {}
    beds_total = ops_beds.get("total") or summary.get("beds_total")
    beds_occ = ops_beds.get("occupied") if ops_beds.get("occupied") is not None else summary.get("beds_occupied")
    beds_now = ops_beds.get("occupancyRate") if ops_beds.get("occupancyRate") is not None else summary.get("occupancy")

    # 기간내 신규/해소 알림 (alert_states first_seen/resolved 기준)
    from .models import AlertState
    since = now - timedelta(hours=hours)
    new_alerts = db.execute(select(AlertState).where(AlertState.first_seen >= since)).scalars().all()
    by_type: dict[str, int] = {}
    for a in new_alerts:
        by_type[a.type] = by_type.get(a.type, 0) + 1

    # 악화 추세 환자 수 (X2, 식별자 없이 카운트만)
    pt_ids = [t.twin_id for t in
              db.execute(select(Twin).where(Twin.twin_type == "patient")).scalars().all()]
    trajs = patient_trajectories(db, pt_ids)
    deteriorating = sum(1 for v in trajs.values() if v.get("deteriorating"))

    fc = cached_forecast("bed_occupancy") or {}
    peak = max((p["value"] for p in fc.get("points", [])), default=None)

    return {
        "window": window, "generatedAt": now.isoformat(),
        "occupancy": {
            "bedsNow": beds_now, "bedsAvg": _avg_occupancy(db, hours),
            "bedsOccupied": beds_occ, "bedsTotal": beds_total,
            "icuNow": (summary.get("icu_occupied") or 0), "icuTotal": summary.get("icu_total"),
            "erWaitMin": summary.get("er_avg_wait"), "erCurrent": summary.get("er_current"),
            "orActive": summary.get("or_active"), "orRooms": summary.get("or_rooms"),
        },
        "alerts": {
            "activeTotal": len(actives), "activeHigh": sum(1 for a in actives if a["severity"] == "high"),
            "newInWindow": len(new_alerts), "byType": by_type,
        },
        "patients": {
            "highRisk": summary.get("patients_high"), "deteriorating": deteriorating,
            "total": summary.get("patients_total"),
        },
        "forecast": {
            "bedSaturationEta": fc.get("saturationEta"), "bedPeak24h": peak,
            "model": (fc.get("model") or {}).get("name"),
        },
    }


def render_markdown(b: dict) -> str:
    o, al, p, f = b["occupancy"], b["alerts"], b["patients"], b["forecast"]
    pct = lambda v: f"{round(v * 100)}%" if isinstance(v, (int, float)) else "—"  # noqa: E731
    lines = [
        f"# 운영 브리핑 ({b['window']}) — {b['generatedAt'][:16]}",
        "",
        "## 점유",
        f"- 병상: {pct(o['bedsNow'])} ({o['bedsOccupied']}/{o['bedsTotal']}) · 기간평균 {pct(o['bedsAvg'])}",
        f"- ICU: {o['icuNow']}/{o['icuTotal']} · ER 대기 {o['erWaitMin']}분(현재 {o['erCurrent']}명) · OR {o['orActive']}/{o['orRooms']}",
        "",
        "## 알림",
        f"- 미해소 {al['activeTotal']}건 (high {al['activeHigh']}) · 기간 신규 {al['newInWindow']}건",
        f"- 유형별: {', '.join(f'{k} {v}' for k, v in al['byType'].items()) or '없음'}",
        "",
        "## 환자(집계)",
        f"- 고위험 {p['highRisk']}명 · 악화추세 {p['deteriorating']}명 / 전체 {p['total']}명",
        "",
        "## 예측",
        f"- 병상 포화 ETA: {f['bedSaturationEta'] or '없음'} · 24h 피크 {pct(f['bedPeak24h'])} ({f['model'] or 'n/a'})",
        "",
        "_비PHI 운영 집계 — 환자 식별자·임상정보 미포함_",
    ]
    return "\n".join(lines)


def render_csv(b: dict) -> str:
    """L2: 평탄 section,key,value 행."""
    rows = ["section,key,value"]
    for section in ("occupancy", "alerts", "patients", "forecast"):
        for k, v in (b.get(section) or {}).items():
            if isinstance(v, dict):
                v = ";".join(f"{kk}={vv}" for kk, vv in v.items())
            rows.append(f"{section},{k},{v}")
    return "\n".join(rows) + "\n"
