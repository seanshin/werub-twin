"""약물 안전 — AI 상호작용 + 식약처 DUR 정본 점검 + ADR(옵트인). best-effort 결합."""


def _med(name):
    return {"medicationCodeableConcept": {"text": name}}


class _HIS:
    def fhir_search(self, rt, **k):
        return {"entry": [{"resource": _med("와파린")}, {"resource": _med("아스피린")}]}

    def bundle_resources(self, b):
        return [e["resource"] for e in (b.get("entry") or [])]

    def fhir_read(self, rt, pid):
        return {"id": pid, "gender": "male", "birthDate": "1958-03-15"}


def test_drug_check_includes_dur(client, doctor_headers, monkeypatch):
    """DUR 정본 블록이 상호작용과 함께 결합되고 환자 나이가 전달된다(비식별)."""
    import twin.routers.patients as pt
    monkeypatch.setattr(pt, "HISClient", _HIS)
    captured = {}

    class _AI:
        def drug_interactions(self, drugs):
            return {"interactions": [{"drug_a": "와파린", "drug_b": "아스피린",
                    "description": "출혈 위험 증가"}], "has_major": True, "interaction_count": 1}

        def dur_check(self, drugs, age=None, pregnant=False):
            captured["age"] = age
            captured["drugs"] = drugs
            return {"contraindications": [], "elderly_warnings": [
                        {"dur_type": "노인주의", "ingr_name": "아스피린", "content": ""}],
                    "duplicate_therapy": [], "age_warnings": [], "has_contraindication": False,
                    "has_warning": True, "dur_types_checked": ["병용금기", "노인주의"], "disclaimer": "식약처 DUR 미러"}
    monkeypatch.setattr(pt, "AIClient", _AI)

    body = client.get("/api/v1/patients/P-1/drug-check", headers=doctor_headers).json()["data"]
    assert body["hasMajor"] is True and body["interactionCount"] == 1
    assert body["dur"]["has_warning"] is True
    assert body["dur"]["elderly_warnings"][0]["ingr_name"] == "아스피린"
    assert captured["age"] == 68  # 1958→2026 (birthDate에서 도출, 비식별)
    assert "와파린" in captured["drugs"]


def test_drug_check_dur_best_effort(client, doctor_headers, monkeypatch):
    """DUR 실패해도 상호작용은 반환(best-effort) — errors에 사유 기록."""
    import twin.routers.patients as pt
    monkeypatch.setattr(pt, "HISClient", _HIS)

    class _AI:
        def drug_interactions(self, drugs):
            return {"interactions": [], "has_major": False, "interaction_count": 0}

        def dur_check(self, drugs, age=None, pregnant=False):
            raise RuntimeError("dur down")
    monkeypatch.setattr(pt, "AIClient", _AI)

    body = client.get("/api/v1/patients/P-1/drug-check", headers=doctor_headers).json()["data"]
    assert "interactions" in body and "dur" not in body
    assert body["errors"]["dur"].startswith("dur down")


def test_drug_check_adr_opt_in(client, doctor_headers, monkeypatch):
    """ADR은 ?adr=true 옵트인 시에만 호출."""
    import twin.routers.patients as pt
    monkeypatch.setattr(pt, "HISClient", _HIS)
    called = {"adr": 0}

    class _AI:
        def drug_interactions(self, drugs):
            return {"interactions": [], "has_major": False}

        def dur_check(self, drugs, age=None, pregnant=False):
            return {"has_warning": False, "has_contraindication": False, "disclaimer": "x"}

        def predict_adverse_drug(self, medications, patient_info=None):
            called["adr"] += 1
            return {"prediction": {"response": "ADR 자문 텍스트"}, "model": "meditron:latest"}
    monkeypatch.setattr(pt, "AIClient", _AI)

    # 기본(adr 미지정) → ADR 미호출
    b0 = client.get("/api/v1/patients/P-1/drug-check", headers=doctor_headers).json()["data"]
    assert "adr" not in b0 and called["adr"] == 0
    # 옵트인 → ADR 호출·요약 포함
    b1 = client.get("/api/v1/patients/P-1/drug-check?adr=true", headers=doctor_headers).json()["data"]
    assert called["adr"] == 1 and b1["adr"]["summary"] == "ADR 자문 텍스트"
