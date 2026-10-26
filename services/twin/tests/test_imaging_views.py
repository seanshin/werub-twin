"""영상 라우터 — analyze(AI판독)·list_studies(PACS메타)·patient_imaging(동의게이트). mock·비PHI."""


class _Orth:
    def first_rendered(self, uid, max_tries=12):
        return (b"\xff\xd8jpeg", "image/jpeg")


class _OrthNone:
    def first_rendered(self, uid, max_tries=12):
        return None


# ── /analyze ──
def test_analyze_ai_read(client, doctor_headers, monkeypatch):
    import twin.routers.imaging as im
    monkeypatch.setattr(im, "OrthancClient", _Orth)

    class _AI:
        def vision_analyze(self, b, modality, body_part="", clinical_info=""):
            return {"findings": "양측 폐야 정상", "impression": "특이소견 없음",
                    "recommendations": "추적 불필요", "model": "medgemma:4b"}
    monkeypatch.setattr(im, "AIClient", _AI)
    d = client.post("/api/v1/imaging/analyze", json={"study_uid": "1.2.3", "modality": "ct"},
                    headers=doctor_headers).json()["data"]
    assert d["studyUID"] == "1.2.3" and d["modality"] == "ct"
    assert d["findings"] == "양측 폐야 정상" and d["impression"] == "특이소견 없음"
    assert d["disclaimer"]                                   # 기본 면책 포함


def test_analyze_no_image_404(client, doctor_headers, monkeypatch):
    import twin.routers.imaging as im
    monkeypatch.setattr(im, "OrthancClient", _OrthNone)
    r = client.post("/api/v1/imaging/analyze", json={"study_uid": "1.2.3"}, headers=doctor_headers)
    assert r.status_code == 404 and r.json()["error"]["code"] == "NO_IMAGE"


def test_analyze_ai_error_502(client, doctor_headers, monkeypatch):
    import twin.routers.imaging as im
    monkeypatch.setattr(im, "OrthancClient", _Orth)

    class _AIBoom:
        def vision_analyze(self, *a, **k):
            raise RuntimeError("AI down")
    monkeypatch.setattr(im, "AIClient", _AIBoom)
    r = client.post("/api/v1/imaging/analyze", json={"study_uid": "1.2.3"}, headers=doctor_headers)
    assert r.status_code == 502 and r.json()["error"]["code"] == "AI_VISION_ERROR"


def test_analyze_requires_auth(client):
    assert client.post("/api/v1/imaging/analyze", json={"study_uid": "1.2.3"}).status_code == 401


# ── /studies (PACS 메타·비PHI) ──
def test_list_studies_formats_dicom_meta(client, doctor_headers, monkeypatch):
    import twin.routers.imaging as im

    class _OrthList:
        def search_studies(self, limit=20, **kw):
            return [{"0020000D": {"Value": ["1.2.840.UID"]}, "00080061": {"Value": ["CT"]},
                     "00080020": {"Value": ["20260601"]}, "00081030": {"Value": ["Chest CT"]},
                     "00201208": {"Value": ["120"]}}]
    monkeypatch.setattr(im, "OrthancClient", _OrthList)
    d = client.get("/api/v1/imaging/studies?limit=10", headers=doctor_headers).json()
    assert d["meta"]["count"] == 1
    s = d["data"][0]
    assert s["studyUID"] == "1.2.840.UID" and s["modality"] == "CT"
    assert s["description"] == "Chest CT" and s["instances"] == "120"


def test_list_studies_pacs_error_502(client, doctor_headers, monkeypatch):
    import twin.routers.imaging as im

    class _OrthBoom:
        def search_studies(self, limit=20, **kw):
            raise RuntimeError("PACS down")
    monkeypatch.setattr(im, "OrthancClient", _OrthBoom)
    r = client.get("/api/v1/imaging/studies", headers=doctor_headers)
    assert r.status_code == 502 and r.json()["error"]["code"] == "PACS_ERROR"


# ── /patient/{id} (동의게이트) ──
def test_patient_imaging_ok(client, doctor_headers, monkeypatch):
    from twin.clients.his import HISClient
    monkeypatch.setattr(HISClient, "twin_imaging",
                        lambda self, pid: {"status": "ok", "studies": [{"studyUid": "u1"}, {"studyUid": "u2"}]})
    d = client.get("/api/v1/imaging/patient/P1", headers=doctor_headers).json()["data"]
    assert d["status"] == "ok" and d["count"] == 2


def test_patient_imaging_consent_required(client, doctor_headers, monkeypatch):
    from twin.clients.his import HISClient
    monkeypatch.setattr(HISClient, "twin_imaging", lambda self, pid: {"status": "consent_required"})
    d = client.get("/api/v1/imaging/patient/P1", headers=doctor_headers).json()["data"]
    assert d["status"] == "consent_required" and d["studies"] == []


def test_patient_imaging_his_error_502(client, doctor_headers, monkeypatch):
    from twin.clients.his import HISClient

    def boom(self, pid):
        raise RuntimeError("down")
    monkeypatch.setattr(HISClient, "twin_imaging", boom)
    r = client.get("/api/v1/imaging/patient/P1", headers=doctor_headers)
    assert r.status_code == 502 and r.json()["error"]["code"] == "HIS_IMAGING_ERROR"
