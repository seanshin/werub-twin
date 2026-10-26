"""모델 드리프트 모니터 (거버넌스 §5) — 축적 파생위험(TwinState) 분포 드리프트.

TwinState(인제스트 시점별 파생 위험·비PHI)를 시간 윈도우로 분할(baseline vs recent),
위험 출력 분포 PSI 계산. **비PHI 집계만** — 개별 환자값 미노출·HIS 재페치 없음.
탐지 로직: risk/drift.py(합성 검증됨). 거버넌스: docs/02-design/risk-model-governance.md §5.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import TwinState
from .risk.drift import drift_report

# 감시 대상 파생 위험(비PHI). TwinState.state 키.
_FEATURES = ("riskScore", "readmissionRisk", "complicationRisk")
_MIN_ROWS = 20          # 윈도우당 ~10 + PSI bins 고려


def compute_drift(db: Session, limit: int = 1000) -> dict:
    """환자 트윈 파생위험 분포 드리프트(baseline 윈도우 vs recent 윈도우 PSI).
    데이터 부족 시 status=insufficient(축적 중)."""
    rows = db.execute(
        select(TwinState).where(TwinState.twin_id.like("patient-%"))
        .order_by(TwinState.ts.desc()).limit(limit)).scalars().all()
    rows = list(reversed(rows))     # 시간 오름차순
    if len(rows) < _MIN_ROWS:
        return {"status": "insufficient", "rows": len(rows),
                "note": "드리프트 측정 데이터 부족 — 스냅샷 축적 중(인제스트 누적)."}
    mid = len(rows) // 2
    base_rows, cur_rows = rows[:mid], rows[mid:]

    def dist(rs: list) -> dict:
        return {f: [v for r in rs
                    if isinstance((v := (r.state or {}).get(f)), (int, float))]
                for f in _FEATURES}

    rep = drift_report(dist(base_rows), dist(cur_rows))
    return {"status": "ok", "rows": len(rows),
            "baselineWindow": [base_rows[0].ts.isoformat(), base_rows[-1].ts.isoformat()],
            "currentWindow": [cur_rows[0].ts.isoformat(), cur_rows[-1].ts.isoformat()],
            **rep}
