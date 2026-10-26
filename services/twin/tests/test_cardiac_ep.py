"""R3 심장 EP — cardiac-ep 오케스트레이션: 스테이징+제출(202)·폴링(LAT glTF+ECG)·프록시."""


def _stage_ok(uid):
    return {"url": "https://twin.example.org/api/twin/api/v1/imaging/staged/tok.h.sig",
            "bytes": 35330496, "instances": 180, "format": "nifti_gz", "deidentified": True}


def test_cardiac_ep_submit(client, doctor_headers, monkeypatch):
    """CT → 스테이징 → AI 제출 → 202 {jobId, pollUrl}. hr·conditions 전달."""
    import twin.imaging_stage as st
    import twin.routers.imaging as im
    monkeypatch.setattr(st, "stage_ct", _stage_ok)
    captured = {}

    class _AI:
        def cardiac_ep_submit(self, pixels_url, hr=None, conditions=None):
            captured.update(url=pixels_url, hr=hr, conditions=conditions)
            return {"job_id": "ep-xyz789", "status": "pending"}
    monkeypatch.setattr(im, "AIClient", _AI)

    r = client.post("/api/v1/imaging/1.2.3.243287/cardiac-ep?hr=75&conditions=lbbb,lvh", headers=doctor_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["jobId"] == "ep-xyz789" and d["pollUrl"].endswith("ep-xyz789")
    assert captured["url"].startswith("https://") and captured["hr"] == 75
    assert captured["conditions"] == ["lbbb", "lvh"]   # 쉼표구분 파싱


def test_cardiac_ep_requires_auth(client):
    r = client.post("/api/v1/imaging/1.2.3/cardiac-ep")
    assert r.status_code == 401


def test_cardiac_ep_status_ready(client, doctor_headers, monkeypatch):
    """done + mesh_url → ready·동일출처 meshUrl·12-lead ECG·LAT min/max."""
    import twin.routers.imaging as im

    class _AI:
        def cardiac_ep_poll(self, job_id):
            return {"status": "done", "mesh_url": "https://s3.example.com/heart_lat.glb",
                    "engine": "eikonal-surrogate-v1.1",
                    "ecg": {"leads": {"I": [0, 1], "II": [0, 1]}, "fs_hz": 500, "duration_ms": 2500},
                    "meta": {"vertices": 5000, "faces": 9800, "seconds": 12, "min_ms": 0, "max_ms": 95, "sites": 5}}
    monkeypatch.setattr(im, "AIClient", _AI)

    d = client.get("/api/v1/imaging/cardiac-ep/ep-xyz789", headers=doctor_headers).json()["data"]
    assert d["ready"] is True
    assert d["meshUrl"] == "/api/v1/imaging/cardiac-ep/ep-xyz789/mesh"   # 프록시(S3 미노출)
    assert "s3.example.com" not in str(d)
    assert d["ecg"]["fs_hz"] == 500 and "II" in d["ecg"]["leads"]
    assert d["lat"]["max_ms"] == 95
    assert d["engine"] == "eikonal-surrogate-v1.1"   # provenance(형상관리)
    assert d["meta"]["sites"] == 5                    # v1.1 다중 개시부


def test_cardiac_ep_status_pending(client, doctor_headers, monkeypatch):
    import twin.routers.imaging as im

    class _AI:
        def cardiac_ep_poll(self, job_id):
            return {"status": "solving", "meta": {}}
    monkeypatch.setattr(im, "AIClient", _AI)

    d = client.get("/api/v1/imaging/cardiac-ep/ep-xyz789", headers=doctor_headers).json()["data"]
    assert d["ready"] is False and d["meshUrl"] is None and d["ecg"] is None and d["status"] == "solving"


def test_cardiac_ep_bad_job(client, doctor_headers):
    r = client.get("/api/v1/imaging/cardiac-ep/bad..%2Fx", headers=doctor_headers)
    assert r.status_code in (400, 404)
