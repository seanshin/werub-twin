"""집단(코호트) 트윈 /kpi/cohort — 병동 계층 위험분포·부담 집계(비PHI)."""
from twin.db import SessionLocal
from twin.models import Twin


def _seed():
    with SessionLocal() as db:
        # facility(bed→ward) 매핑
        db.add(Twin(twin_id="bed-1", twin_type="facility", model="f.v1",
                    current_state={"ward": "ICU"}, data_sources=["his"], relations=[]))
        db.add(Twin(twin_id="bed-2", twin_type="facility", model="f.v1",
                    current_state={"ward": "GW"}, data_sources=["his"], relations=[]))
        # 환자 트윈
        rows = [
            ("p1", "bed-1", "high", 0.8, 0.3, 5, 7),
            ("p2", "bed-1", "medium", 0.4, 0.1, 2, 3),
            ("p3", "bed-2", "low", 0.1, 0.05, 1, 1),
        ]
        for pid, bed, lvl, sc, rr, cond, meds in rows:
            db.add(Twin(twin_id=f"patient-{pid}", twin_type="patient", model="p.v1",
                        current_state={"patientRef": f"Patient/{pid}", "bedRef": bed,
                                       "riskLevel": lvl, "riskScore": sc, "readmissionRisk": rr,
                                       "conditionsCount": cond, "activeMedsCount": meds},
                        data_sources=["his"], relations=[]))
        db.commit()


def test_cohort_risk_distribution_and_wards(client, doctor_headers):
    _seed()
    r = client.get("/api/v1/kpi/cohort", headers=doctor_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["metric"] == "cohort" and d["total"] == 3
    assert d["high"] == 1 and d["medium"] == 1 and d["low"] == 1
    assert d["highPct"] == round(1 / 3, 4)
    assert d["meanRiskScore"] == round((0.8 + 0.4 + 0.1) / 3, 4)
    # 병동 계층
    by = {w["ward"]: w for w in d["byWard"]}
    assert by["ICU"]["total"] == 2 and by["ICU"]["high"] == 1
    assert by["GW"]["total"] == 1 and by["GW"]["low"] == 1
    # 정렬: high 많은 병동 우선
    assert d["byWard"][0]["ward"] == "ICU"


def test_cohort_burden_means(client, doctor_headers):
    _seed()
    d = client.get("/api/v1/kpi/cohort", headers=doctor_headers).json()["data"]
    assert d["burden"]["cond"] == round((5 + 2 + 1) / 3, 2)
    assert d["burden"]["meds"] == round((7 + 3 + 1) / 3, 2)


def test_cohort_non_phi(client, doctor_headers):
    """집계 출력에 환자 식별자(patientRef) 미노출(비PHI)."""
    _seed()
    body = client.get("/api/v1/kpi/cohort", headers=doctor_headers).text
    assert "Patient/p1" not in body and "patientRef" not in body


def test_cohort_empty(client, doctor_headers):
    d = client.get("/api/v1/kpi/cohort", headers=doctor_headers).json()["data"]
    assert d["total"] == 0 and d["meanRiskScore"] is None and d["byWard"] == []


def test_cohort_cached(client, monkeypatch):
    """부하대비: 코호트 집계(환자별 trajectory 비쌈) 단기 캐시 — TTL 내 동일 객체 / ttl0 무캐시."""
    from twin import cache
    from twin.config import settings
    from twin.db import SessionLocal
    from twin.routers.kpi import cohort_kpi
    cache._store.clear()
    with SessionLocal() as db:
        r1 = cohort_kpi(db)
        r2 = cohort_kpi(db)
    assert r2 is r1                              # TTL 내 캐시 재사용
    monkeypatch.setattr(settings, "kpi_cohort_cache_ttl", 0)
    cache._store.clear()
    with SessionLocal() as db:
        assert cohort_kpi(db) is not cohort_kpi(db)   # 무캐시
