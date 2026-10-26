"""Synthea 합성 환자 — list_patients·backtest(ASCVD 정합검증)·trajectory. _DIR 픽스처·비PHI."""
import json
import os

import pytest


def _patient_entry(pid="syn-1", given="홍", family="길동", gender="male", birth="1960-01-01"):
    return {"resource": {"resourceType": "Patient", "id": pid,
                         "name": [{"given": [given], "family": family}],
                         "gender": gender, "birthDate": birth}}


def _obs(loinc, value, date):
    return {"resource": {"resourceType": "Observation", "effectiveDateTime": f"{date}T00:00:00Z",
                         "code": {"coding": [{"code": loinc}]}, "valueQuantity": {"value": value}}}


def _cv_condition(onset="2015-01-01"):
    return {"resource": {"resourceType": "Condition", "onsetDateTime": f"{onset}T00:00:00Z",
                         "code": {"coding": [{"code": "22298006", "display": "Myocardial infarction"}]}}}


def _write_bundle(d, fname, entries):
    with open(os.path.join(d, fname), "w") as fh:
        json.dump({"resourceType": "Bundle", "entry": entries}, fh)


@pytest.fixture
def synthea_dir(tmp_path, monkeypatch):
    import twin.routers.synthea as syn
    monkeypatch.setattr(syn, "_DIR", str(tmp_path))
    return str(tmp_path)


def test_list_patients_excludes_infra(client, doctor_headers, synthea_dir):
    _write_bundle(synthea_dir, "patient_a.json", [_patient_entry("a", family="김")])
    _write_bundle(synthea_dir, "patient_b.json", [_patient_entry("b", family="이")])
    _write_bundle(synthea_dir, "hospitalInformation1.json", [_patient_entry("h")])  # 제외
    r = client.get("/api/v1/synthea/patients", headers=doctor_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["meta"]["count"] == 2                          # hospital* 제외
    files = {p["file"] for p in d["data"]}
    assert files == {"patient_a.json", "patient_b.json"}


def test_list_patients_skips_bad_json(client, doctor_headers, synthea_dir):
    _write_bundle(synthea_dir, "patient_ok.json", [_patient_entry("ok")])
    with open(os.path.join(synthea_dir, "patient_bad.json"), "w") as fh:
        fh.write("{ not json")
    d = client.get("/api/v1/synthea/patients", headers=doctor_headers).json()
    assert d["meta"]["count"] == 1                          # 손상 파일은 스킵


def test_backtest_calibration(client, doctor_headers, synthea_dir):
    """초기시점 ASCVD 예측 + 이후 CV 이벤트 → 보정 버킷 집계."""
    _write_bundle(synthea_dir, "patient_cv.json", [
        _patient_entry(gender="male", birth="1960-01-01"),
        _obs("2093-3", 240, "2010-06-01"),    # total_chol (age 50)
        _obs("2085-9", 38, "2010-06-01"),     # hdl
        _obs("8480-6", 145, "2010-06-01"),    # sbp
        _cv_condition("2015-03-01"),          # 예측 이후 이벤트
    ])
    r = client.get("/api/v1/synthea/backtest", headers=doctor_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["evaluated"] == 1
    total_events = sum(b["events"] for b in d["calibration"])
    total_n = sum(b["n"] for b in d["calibration"])
    assert total_n == 1 and total_events == 1               # 1명·이벤트 관측됨
    assert {b["bucket"] for b in d["calibration"]} == {"low", "borderline", "intermediate", "high"}


def test_trajectory_and_404(client, doctor_headers, synthea_dir):
    _write_bundle(synthea_dir, "patient_t.json", [
        _patient_entry(birth="1965-01-01"),
        _obs("2093-3", 200, "2012-01-01"), _obs("2085-9", 50, "2012-01-01")])
    r = client.get("/api/v1/synthea/patients/patient_t.json/trajectory", headers=doctor_headers)
    assert r.status_code == 200
    assert "data" in r.json()
    # 부재 파일 → 404
    assert client.get("/api/v1/synthea/patients/none.json/trajectory",
                      headers=doctor_headers).status_code == 404
