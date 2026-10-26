"""AIClient 단위 — 요청 구성·응답 파싱(외부 HTTP는 FakeClient 주입). 커버리지 하드닝."""
import httpx
import pytest

from twin.clients.ai import AIClient


class _Resp:
    def __init__(self, payload, status=200):
        self._p, self.status_code = payload, status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError("err", request=None, response=None)

    def json(self):
        return self._p


class _Fake:
    """httpx.Client 대역 — 호출 기록 + 고정 응답.

    AIClient가 전 요청을 `_client.request(method, url, **kw)`(서킷브레이커 경유)로 보내므로
    `request`만 구현. `.calls`는 기존 형식 `(method, url, json, files, data, headers)` 유지."""
    def __init__(self, payload, status=200):
        self.payload, self.status, self.calls = payload, status, []

    def request(self, method, url, json=None, files=None, data=None, headers=None, params=None):
        self.calls.append((method, url, json, files, data, headers))
        return _Resp(self.payload, self.status)


def _client(payload):
    c = AIClient()
    c._client = _Fake(payload)
    from twin.circuit import breaker            # 서킷 격리 — 이전 테스트 잔여 실패 방지
    br = breaker("ai")
    br.failures, br.open_until = 0, 0.0
    return c


def test_predict_readmission_envelope():
    c = _client({"risk": 0.3})
    out = c.predict_readmission(age=70, sex="M", diagnoses=["I50"], length_of_stay=5)
    assert out == {"risk": 0.3}
    m, url, body, *_ = c._client.calls[0]
    assert url.endswith("/predict/readmission") and "patient_data" in body
    assert body["patient_data"]["lengthOfStay"] == 5


def test_predict_complication_diagnosis_toplevel():
    c = _client({"risk": 0.1})
    c.predict_complication(age=60, sex="F", diagnosis="J18")
    body = c._client.calls[0][2]
    assert body["diagnosis"] == "J18" and "patient_data" in body


def test_chat_parses_openai_choices():
    """OpenAI 형식(`choices[0].message.content`) 우선 파싱 — /v1/chat/completions 전환."""
    c = _client({"choices": [{"message": {"content": "안녕"}, "finish_reason": "stop"}]})
    assert c.chat([{"role": "user", "content": "hi"}]) == "안녕"
    assert c._client.calls[0][1] == "/v1/chat/completions"


def test_chat_falls_back_to_legacy_ollama_shape():
    """구형 Ollama 응답 형식 폴백 유지(서버 롤백 대비·무회귀)."""
    assert _client({"message": {"content": "안녕"}}).chat([]) == "안녕"
    assert _client({"response": "resp"}).chat([]) == "resp"
    assert _client({}).chat([]) == ""


def test_chat_sends_fixed_inference_params():
    """[표7-7]·§11 회귀 고정 — 추론 파라미터를 서버 기본값에 맡기지 않고 명시 전송.

    프로덕션 실측: 미지정(서버 기본) 3회 → 3가지 출력 / temperature=0 → 3회 동일.
    이 단언이 깨지면 출력 비결정성이 되살아난다(FMEA F26).
    """
    from twin.config import settings
    c = _client({"choices": [{"message": {"content": "x"}}]})
    c.chat([{"role": "user", "content": "q"}])
    body = c._client.calls[0][2]
    assert body["temperature"] == settings.ai_chat_temperature
    assert body["top_p"] == settings.ai_chat_top_p
    # 결정성의 실제 수단은 seed 고정(temperature=0은 언어 붕괴·JSON 파손으로 채택 불가 — 실측)
    assert body["seed"] == settings.ai_chat_seed
    assert settings.ai_chat_temperature > 0.0, "temp=0은 qwen2.5 언어 붕괴 유발(실측)"
    assert body["max_tokens"] == settings.ai_chat_max_tokens
    assert body["model"] == settings.ai_chat_model
    assert body["stream"] is False


def test_chat_warns_on_truncation(caplog):
    """finish_reason=length(max_tokens 잘림) → 경고([표7-2] 임상정보 누락 감시)."""
    c = _client({"choices": [{"message": {"content": "잘린 답"}, "finish_reason": "length"}]})
    with caplog.at_level("WARNING", logger="twin.ai"):
        assert c.chat([]) == "잘린 답"
    assert any("max_tokens" in r.message for r in caplog.records)


def test_inference_manifest_reports_fixed_values():
    """신청서 §11·§12 기재용 매니페스트가 실제 설정을 보고."""
    from twin.clients.ai import AIClient
    from twin.config import settings
    m = AIClient.inference_manifest()
    assert m["endpoint"] == "/v1/chat/completions"
    assert m["model"] == settings.ai_chat_model
    assert m["model_digest"] == settings.ai_chat_model_digest   # §12 버전 고정
    assert m["temperature"] == settings.ai_chat_temperature
    assert m["seed"] == settings.ai_chat_seed


def _routing(model, digest):
    """AI 서버 v2.124.14 실측 계약 — `/v1/chat/completions`는 model=None(호출자 명시)."""
    return {"server_version": "2.124.14", "engine": {"name": "ollama", "version": "0.30.11"},
            "routes": {"/v1/chat/completions": {"model": None, "digest": None},
                       "/api/medical/reference": {"model": model, "digest": digest},
                       "/api/chat/enhanced(medical)": {"pipeline": [
                           {"model": "pipeline-only:3b", "digest": "PIPE1234"}]}}}


def test_model_drift_match_and_drift(monkeypatch):
    """digest 드리프트 감지 — 라이브 라우팅 digest ↔ 고정값 대조([표8-1] 변경 판단).

    `/v1` 경로는 digest가 없으므로 **같은 모델을 쓰는 다른 경로**에서 찾아야 한다(실측 계약).
    """
    from twin.clients.ai import AIClient
    from twin.config import settings
    c = _client({})
    monkeypatch.setattr(AIClient, "model_routing",
                        lambda self: _routing(settings.ai_chat_model, settings.ai_chat_model_digest))
    m = c.check_chat_model_drift()
    assert m["status"] == "match" and m["engine"] == "ollama/0.30.11"
    monkeypatch.setattr(AIClient, "model_routing",
                        lambda self: _routing(settings.ai_chat_model, "DEADBEEF"))
    d = c.check_chat_model_drift()
    assert d["status"] == "drift" and d["live"] == "DEADBEEF"


def test_digest_lookup_searches_pipeline_steps():
    """파이프라인 단계 내 모델도 digest 탐색 대상(enhanced 경로 구조)."""
    from twin.clients.ai import AIClient
    r = _routing("other:1b", "xxx")
    assert AIClient._digest_for_model(r, "pipeline-only:3b") == "PIPE1234"


def test_digest_unknown_when_model_absent_in_routes(monkeypatch):
    """라우팅에 해당 모델이 없으면 unknown(오탐 대신 정직한 미확정)."""
    from twin.clients.ai import AIClient
    c = _client({})
    monkeypatch.setattr(AIClient, "model_routing", lambda self: _routing("무관모델:1b", "zzz"))
    assert c.check_chat_model_drift()["status"] == "unknown"


def test_model_drift_unknown_when_api_absent(monkeypatch):
    """라우팅 API 미응답·digest 미확정 → unknown(경고 아님·서버 미지원 graceful)."""
    from twin.clients.ai import AIClient
    c = _client({})
    monkeypatch.setattr(AIClient, "model_routing", lambda self: None)
    assert c.check_chat_model_drift()["status"] == "unknown"


def test_rag_search_filter_passthrough():
    c = _client({"results": []})
    c.rag_search("q", top_k=5, filter={"owner": "x"})
    body = c._client.calls[0][2]
    assert body["filter"] == {"owner": "x"} and body["top_k"] == 5


def test_rag_search_omits_filter_when_none():
    c = _client({"results": []})
    c.rag_search("q")
    assert "filter" not in c._client.calls[0][2]


def test_rag_index_and_delete():
    c = _client({"ok": True})
    c.rag_index("d1", "text", {"ns": "twin-kb"})
    assert c._client.calls[0][2]["id"] == "d1"
    assert _client({"deleted": 1}).rag_delete("d1") == {"deleted": 1}


def test_dur_check_body():
    c = _client({"has_warning": True})
    c.dur_check(["a", "b"], age=80, pregnant=False)
    body = c._client.calls[0][2]
    assert body["drugs"] == ["a", "b"] and body["age"] == 80


def test_drug_interactions_and_adr():
    assert _client({"interactions": []}).drug_interactions(["a", "b"]) == {"interactions": []}
    c = _client({"prediction": {}})
    c.predict_adverse_drug(["x"], {"age": 70})
    assert c._client.calls[0][2]["medications"] == ["x"]


def test_reference_and_law():
    c = _client({"answer": "a"})
    c.medical_reference("협심증?")
    assert "query" in c._client.calls[0][2] and "question" in c._client.calls[0][2]
    assert _client({"answer": "법"}).medical_law_ask("동의?") == {"answer": "법"}


def test_organ_mesh_submit_poll():
    c = _client({"job_id": "j1", "status": "pending"})
    c.organ_mesh_submit("https://x/n.nii.gz", mode="fast", roi="heart")
    body = c._client.calls[0][2]
    assert body["roi"] == "heart" and body["mode"] == "fast"
    c2 = _client({"status": "done", "mesh_url": "s3://m"})
    assert c2.organ_mesh_poll("j1")["status"] == "done"
    assert c2._client.calls[0][1].endswith("/organ-mesh/j1")


def test_cardiac_ep_submit_conditions():
    c = _client({"job_id": "ep1"})
    c.cardiac_ep_submit("https://x/n.nii.gz", hr=75, conditions=["lbbb"])
    body = c._client.calls[0][2]
    assert body["hr"] == 75 and body["conditions"] == ["lbbb"]
    # hr 없으면 키 생략
    c2 = _client({"job_id": "ep2"})
    c2.cardiac_ep_submit("https://x/n.nii.gz")
    assert "hr" not in c2._client.calls[0][2]


def test_vision_methods_multipart_no_content_type():
    c = _client({"findings": "정상"})
    c.vision_dual_read(b"img", modality="CT", body_part="chest")
    m, url, body, files, data, headers = c._client.calls[0]
    assert url.endswith("/dual-read") and files and data["language"] == "ko"
    assert "Content-Type" not in headers          # 멀티파트는 Content-Type 제거
    _client({"is_medical": True}).vision_precheck(b"img", "CT")
    _client({"grade": 1}).vision_structured(b"img", "CT", "chest")


def test_clinical_translate_and_explain():
    assert _client({"translation": "번역"}).clinical_translate("text")["translation"] == "번역"
    c = _client({"explanation": "x"})
    c.medical_explain("J18")
    assert c._client.calls[0][2]["diagnosis"] == "J18"


def test_physiology_payload_passthrough():
    c = _client({"series": {}})
    c.physiology({"age": 60, "sex": "M"})
    assert c._client.calls[0][2]["age"] == 60


def test_raise_for_status_propagates():
    c = _client({})
    c._client.status = 500                       # 서버 5xx → raise_for_status 전파
    with pytest.raises(httpx.HTTPStatusError):
        c.predict_readmission(age=1, sex="M", diagnoses=[], length_of_stay=1)
