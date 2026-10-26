"""A5 예후 백테스트 하니스 — 판정(verdict)·검정력 + 관리자 엔드포인트."""
import numpy as np

from twin.risk.prognostic import backtest

RNG = np.random.default_rng(7)


def test_backtest_well_calibrated_good():
    pred = RNG.uniform(0.05, 0.6, 800)
    obs = (RNG.uniform(size=pred.size) < pred).astype(float)
    r = backtest(pred, obs, model="PREVENT", horizon="10yr")
    assert r["bands"]["calibration"] == "good"
    assert r["overall"] in ("good", "moderate") and r["lowPower"] is False
    assert r["model"] == "PREVENT"


def test_backtest_overprediction_poor():
    pred = RNG.uniform(0.5, 0.9, 600)
    obs = (RNG.uniform(size=pred.size) < pred * 0.3).astype(float)  # 관측 << 예측
    r = backtest(pred, obs)
    assert r["bands"]["calibration"] == "poor"
    assert r["overall"] == "poor"


def test_backtest_low_power_flag():
    r = backtest([0.2, 0.5, 0.8, 0.3], [0, 1, 1, 0])
    assert r["lowPower"] is True and "검정력 부족" in r["verdict"]


def test_backtest_endpoint_admin_only(client, admin_headers, doctor_headers):
    body = {"records": [{"risk": 0.2, "obs": 0}, {"risk": 0.6, "obs": 1},
                        {"risk": 0.4, "obs": 0}, {"risk": 0.8, "obs": 1}],
            "model": "PCE", "horizon": "10yr"}
    assert client.post("/api/v1/kpi/prognostic-backtest", json=body, headers=doctor_headers).status_code == 403
    r = client.post("/api/v1/kpi/prognostic-backtest", json=body, headers=admin_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    assert "bands" in d and d["model"] == "PCE" and d["n"] == 4


def test_backtest_endpoint_too_few(client, admin_headers):
    r = client.post("/api/v1/kpi/prognostic-backtest",
                    json={"records": [{"risk": 0.2, "obs": 0}]}, headers=admin_headers)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "TOO_FEW"
