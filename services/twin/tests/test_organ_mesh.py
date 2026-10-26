"""R2 C단계 — 장기 메시(glTF) 오케스트레이션: 스테이징+제출(202)·폴링·동일출처 프록시."""


def _stage_ok(uid):
    return {"url": "https://twin.example.org/api/twin/api/v1/imaging/staged/tok.1.sig",
            "bytes": 35330496, "instances": 133, "format": "nifti_gz", "deidentified": True}


def test_organ_mesh_submit(client, doctor_headers, monkeypatch):
    """CT 스터디 → 스테이징 → AI 제출 → 202 {jobId, pollUrl}."""
    import twin.imaging_stage as st
    import twin.routers.imaging as im
    monkeypatch.setattr(st, "stage_ct", _stage_ok)
    captured = {}

    class _AI:
        def organ_mesh_submit(self, pixels_url, mode="fast", roi="lung"):
            captured["url"] = pixels_url
            captured["mode"] = mode
            return {"job_id": "avt-abc123", "poll_url": "/api/vision/medical/organ-mesh/avt-abc123", "status": "pending"}
    monkeypatch.setattr(im, "AIClient", _AI)

    r = client.post("/api/v1/imaging/1.2.3.243062/organ-mesh?mode=fast&roi=lung", headers=doctor_headers)
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["jobId"] == "avt-abc123" and d["pollUrl"].endswith("avt-abc123")
    assert captured["url"].startswith("https://") and captured["mode"] == "fast"


def test_organ_mesh_requires_auth(client):
    r = client.post("/api/v1/imaging/1.2.3/organ-mesh")  # API 키 없음
    assert r.status_code == 401


def test_organ_mesh_status_ready(client, doctor_headers, monkeypatch):
    """done + mesh_url → ready·동일출처 meshUrl(S3 presigned 미노출)."""
    import twin.routers.imaging as im

    class _AI:
        def organ_mesh_poll(self, job_id):
            return {"status": "done", "mesh_url": "https://s3.example.com/x.glb",
                    "meta": {"organs": ["lung_upper_lobe_left", "lung_lower_lobe_left"], "faces": 844642, "seconds": 15, "mode": "fast"}}
    monkeypatch.setattr(im, "AIClient", _AI)

    d = client.get("/api/v1/imaging/organ-mesh/avt-abc123", headers=doctor_headers).json()["data"]
    assert d["ready"] is True
    assert d["meshUrl"] == "/api/v1/imaging/organ-mesh/avt-abc123/mesh"  # 프록시(S3 url 미노출)
    assert "s3.example.com" not in str(d)
    assert d["meta"]["faces"] == 844642 and len(d["meta"]["organs"]) == 2


def test_organ_mesh_status_pending(client, doctor_headers, monkeypatch):
    import twin.routers.imaging as im

    class _AI:
        def organ_mesh_poll(self, job_id):
            return {"status": "segmenting", "meta": {}}
    monkeypatch.setattr(im, "AIClient", _AI)

    d = client.get("/api/v1/imaging/organ-mesh/avt-abc123", headers=doctor_headers).json()["data"]
    assert d["ready"] is False and d["meshUrl"] is None and d["status"] == "segmenting"


def test_organ_mesh_bad_job(client, doctor_headers):
    r = client.get("/api/v1/imaging/organ-mesh/bad..slash%2Fx", headers=doctor_headers)
    assert r.status_code in (400, 404)  # 잘못된 job_id 형식


def test_mesh_url_ssrf_guard():
    """C1: mesh_url SSRF 가드 — 허용 호스트만, 사설/메타데이터/http 차단."""
    from twin.routers.imaging import _mesh_url_allowed
    # 허용: 객체스토리지(접미사) + AI base 호스트
    assert _mesh_url_allowed("https://s3.ap-northeast-1.wasabisys.com/bucket/x.glb") is True
    assert _mesh_url_allowed("https://foo.amazonaws.com/x.glb") is True
    # 차단: 내부 서비스·사설/메타데이터 IP·http·비허용 도메인
    assert _mesh_url_allowed("https://orthanc:8042/x") is False
    assert _mesh_url_allowed("https://169.254.169.254/latest/meta-data/") is False
    assert _mesh_url_allowed("https://10.0.0.5/x.glb") is False
    assert _mesh_url_allowed("https://127.0.0.1/x") is False
    assert _mesh_url_allowed("http://s3.wasabisys.com/x.glb") is False  # https 강제
    assert _mesh_url_allowed("https://evil.com/x.glb") is False
