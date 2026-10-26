"""PdM 위험 룰 단위 테스트."""
from datetime import datetime, timedelta, timezone

from twin.risk import pdm

NOW = datetime(2026, 6, 8, tzinfo=timezone.utc)


def test_overdue_inspection_flags_and_raises_risk():
    r = pdm.score(status="ACTIVE", next_inspection=NOW - timedelta(days=10),
                  last_maintenance_at=NOW - timedelta(days=30), now=NOW)
    assert r["overdueInspection"] is True
    assert r["riskScore"] >= 0.5


def test_healthy_device_low_risk():
    r = pdm.score(status="ACTIVE", next_inspection=NOW + timedelta(days=120),
                  last_maintenance_at=NOW - timedelta(days=10),
                  maintenance_count=2, failure_count=0, now=NOW)
    assert r["riskLevel"] == "low"
    assert r["overdueInspection"] is False


def test_broken_status_forces_high():
    r = pdm.score(status="BROKEN", next_inspection=NOW + timedelta(days=100),
                  last_maintenance_at=NOW - timedelta(days=5), now=NOW)
    assert r["riskScore"] >= 0.9 and r["riskLevel"] == "high"


def test_no_maintenance_history_adds_risk():
    r = pdm.score(status="ACTIVE", next_inspection=NOW + timedelta(days=100),
                  last_maintenance_at=None, now=NOW)
    assert r["riskScore"] >= 0.15
