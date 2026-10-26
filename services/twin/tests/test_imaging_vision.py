"""E5 영상 AI 고도화 — 사전검증(precheck) + 이중판독(dual-read). 온디맨드·미저장·감사."""


class _Orth:
    def first_rendered(self, uid, max_tries=12):
        return (b"\xff\xd8jpeg", "image/jpeg")


class _OrthNone:
    def first_rendered(self, uid, max_tries=12):
        return None


def test_precheck(client, doctor_headers, monkeypatch):
    import twin.routers.imaging as im
    monkeypatch.setattr(im, "OrthancClient", _Orth)
    captured = {}

    class _AI:
        def vision_precheck(self, b, modality=""):
            captured["modality"] = modality
            return {"is_medical": True, "classification": {"modality": "xray", "body_part": "chest"},
                    "quality": {"issues": ["BLURRY"], "resolution": "1841x1955", "exposure_ok": True},
                    "confidence": 0.95, "model": "medgemma:4b"}
    monkeypatch.setattr(im, "AIClient", _AI)

    d = client.post("/api/v1/imaging/precheck", json={"study_uid": "1.2.3"}, headers=doctor_headers).json()["data"]
    assert d["isMedical"] is True
    assert d["classification"]["modality"] == "xray" and d["classification"]["body_part"] == "chest"
    assert d["issues"] == ["BLURRY"] and d["confidence"] == 0.95


def test_precheck_no_image(client, doctor_headers, monkeypatch):
    import twin.routers.imaging as im
    monkeypatch.setattr(im, "OrthancClient", _OrthNone)
    r = client.post("/api/v1/imaging/precheck", json={"study_uid": "1.2.3"}, headers=doctor_headers)
    assert r.status_code == 404


def test_dual_read(client, doctor_headers, monkeypatch):
    import twin.routers.imaging as im
    monkeypatch.setattr(im, "OrthancClient", _Orth)

    class _AI:
        def vision_dual_read(self, b, modality, body_part="", clinical_info=""):
            return {"primary_read": {"findings": "양측 폐 정상"},
                    "secondary_read": {"findings": "이상 없음"},
                    "comparison": {"dual_read_complete": True, "disclaimer": "전문의 최종 판독"}}
    monkeypatch.setattr(im, "AIClient", _AI)

    d = client.post("/api/v1/imaging/dual-read", json={"study_uid": "1.2.3", "modality": "xray"},
                    headers=doctor_headers).json()["data"]
    assert d["primary"]["findings"] == "양측 폐 정상"
    assert d["secondary"]["findings"] == "이상 없음"
    assert d["comparison"]["dual_read_complete"] is True


def test_dual_read_requires_auth(client):
    r = client.post("/api/v1/imaging/dual-read", json={"study_uid": "1.2.3"})  # API 키 없음
    assert r.status_code == 401


def test_structured(client, doctor_headers, monkeypatch):
    import twin.routers.imaging as im
    monkeypatch.setattr(im, "OrthancClient", _Orth)
    captured = {}

    class _AI:
        def vision_structured(self, b, modality, body_part=""):
            captured["modality"] = modality
            captured["body_part"] = body_part
            return {"report": {"category": "Lung-RADS 2", "findings": "양성 결절", "follow_up": "12개월 추적"},
                    "model": "medgemma:4b", "disclaimer": "AI 참고용"}
    monkeypatch.setattr(im, "AIClient", _AI)

    d = client.post("/api/v1/imaging/structured",
                    json={"study_uid": "1.2.3", "modality": "ct", "body_part": "chest"},
                    headers=doctor_headers).json()["data"]
    assert d["studyUID"] == "1.2.3" and d["modality"] == "ct"
    assert d["report"]["category"] == "Lung-RADS 2"
    assert d["model"] == "medgemma:4b"
    assert captured["modality"] == "ct" and captured["body_part"] == "chest"


def test_structured_no_image(client, doctor_headers, monkeypatch):
    import twin.routers.imaging as im
    monkeypatch.setattr(im, "OrthancClient", _OrthNone)
    r = client.post("/api/v1/imaging/structured", json={"study_uid": "1.2.3"}, headers=doctor_headers)
    assert r.status_code == 404


def test_structured_requires_auth(client):
    r = client.post("/api/v1/imaging/structured", json={"study_uid": "1.2.3"})  # API 키 없음
    assert r.status_code == 401


def test_compare(client, doctor_headers, monkeypatch):
    import twin.routers.imaging as im
    monkeypatch.setattr(im, "OrthancClient", _Orth)

    class _AI:
        def vision_compare(self, cur, pri, modality, body_part=""):
            return {"findings": "결절 크기 변화 없음", "impression": "안정적",
                    "comparison": {"change": "stable"}, "model": "medgemma:4b"}
    monkeypatch.setattr(im, "AIClient", _AI)

    d = client.post("/api/v1/imaging/compare",
                    json={"current_study": "1.2.3", "prior_study": "1.2.2", "modality": "ct"},
                    headers=doctor_headers).json()["data"]
    assert d["current"] == "1.2.3" and d["prior"] == "1.2.2"
    assert d["impression"] == "안정적"
    assert d["comparison"]["change"] == "stable"


def test_compare_no_prior_image(client, doctor_headers, monkeypatch):
    """현재는 있고 이전 영상이 없으면 404(현재/이전 모두 필요)."""
    import twin.routers.imaging as im

    class _OrthOnlyCurrent:
        def first_rendered(self, uid, max_tries=12):
            return (b"\xff\xd8jpeg", "image/jpeg") if uid == "cur" else None
    monkeypatch.setattr(im, "OrthancClient", _OrthOnlyCurrent)
    r = client.post("/api/v1/imaging/compare",
                    json={"current_study": "cur", "prior_study": "missing"}, headers=doctor_headers)
    assert r.status_code == 404


def test_compare_requires_auth(client):
    r = client.post("/api/v1/imaging/compare", json={"current_study": "a", "prior_study": "b"})
    assert r.status_code == 401


def test_translate(client, doctor_headers, monkeypatch):
    """영문 판독문 → 한국어(MedGemma는 ko 미준수 → 사후 번역)."""
    import twin.routers.imaging as im
    captured = {}

    class _AI:
        def clinical_translate(self, text):
            captured["text"] = text
            return {"translation": "흉부 CT. 폐는 깨끗합니다.", "model": "qwen2.5:7b", "tokens": 42}
    monkeypatch.setattr(im, "AIClient", _AI)

    d = client.post("/api/v1/imaging/translate",
                    json={"text": "Chest CT. The lungs are clear."},
                    headers=doctor_headers).json()["data"]
    assert d["translation"] == "흉부 CT. 폐는 깨끗합니다."
    assert d["model"] == "qwen2.5:7b"
    assert captured["text"] == "Chest CT. The lungs are clear."


def test_translate_blocks_phi_identifier(client, doctor_headers):
    """주민번호/MRN 추정 숫자열 → 400 차단(H2 일관, AI 미전송)."""
    r = client.post("/api/v1/imaging/translate",
                    json={"text": "Patient 900101-1234567 chest CT clear."}, headers=doctor_headers)
    assert r.status_code == 400 and r.json()["error"]["code"] == "PHI_SUSPECTED"


def test_translate_too_short(client, doctor_headers):
    r = client.post("/api/v1/imaging/translate", json={"text": "x"}, headers=doctor_headers)
    assert r.status_code == 400


def test_translate_requires_auth(client):
    r = client.post("/api/v1/imaging/translate", json={"text": "Chest CT clear."})
    assert r.status_code == 401


def test_analyze_blocks_phi_in_clinical_info(client, doctor_headers, monkeypatch):
    """A-1 회귀 — clinical_info의 식별자 추정 숫자열 → 400(AI 미전송·PHI 유출 차단)."""
    import twin.routers.imaging as im
    called = {"ai": False}

    class _AI:
        def vision_analyze(self, *a, **k):
            called["ai"] = True
            return {}
    monkeypatch.setattr(im, "OrthancClient", _Orth)
    monkeypatch.setattr(im, "AIClient", _AI)
    r = client.post("/api/v1/imaging/analyze",
                    json={"study_uid": "1.2.3", "clinical_info": "홍길동 900101-1234567 결절 f/u"},
                    headers=doctor_headers)
    assert r.status_code == 400 and r.json()["error"]["code"] == "PHI_SUSPECTED"
    assert called["ai"] is False   # AI 서버 호출 전에 차단(유출 방지)


def test_dual_read_blocks_phi_in_clinical_info(client, doctor_headers, monkeypatch):
    """A-1 회귀 — dual-read clinical_info도 동일 가드."""
    import twin.routers.imaging as im
    monkeypatch.setattr(im, "OrthancClient", _Orth)
    r = client.post("/api/v1/imaging/dual-read",
                    json={"study_uid": "1.2.3", "clinical_info": "MRN 12345678"},
                    headers=doctor_headers)
    assert r.status_code == 400 and r.json()["error"]["code"] == "PHI_SUSPECTED"
