"""WeRU.B 메디컬 AI 서버 클라이언트.

예측(재입원/합병증)·영상 판독·FHIR 래퍼. 인증: X-Medical-Key.
참조: API_REFERENCE — /api/medical/predict/*, /api/vision/medical/*, /api/fhir/*

**서킷브레이커**: 모든 요청은 `_request()` 단일 진입점을 경유해 `breaker("ai")`로 감싼다.
AI 서버 장애(5xx·연결불가) 시 read 180s 대기 없이 빠르게 차단(HIS `_authed_get` 패턴 미러).
이 헬퍼는 향후 R3(`/v1/chat/completions` 전환·추론 파라미터 고정·OpenAI 응답 파싱)의 **단일
변경점**이기도 하다 — 엔드포인트·파라미터·응답 파싱을 여기서만 바꾸면 23개 호출부는 불변.
"""
from __future__ import annotations

import logging
from typing import Any

import httpx

from ..config import settings

log = logging.getLogger("twin.ai")


class AIClient:
    def __init__(self) -> None:
        self._base = settings.ai_base_url.rstrip("/")
        # predict/vision은 LLM 추론이라 지연 큼 → 넉넉히. 비동기 잡으로 호출 권장.
        self._client = httpx.Client(base_url=self._base, timeout=httpx.Timeout(connect=10.0, read=180.0, write=30.0, pool=10.0))

    def _headers(self) -> dict[str, str]:
        h = {"Content-Type": "application/json"}
        if settings.ai_medical_key:
            h["X-Medical-Key"] = settings.ai_medical_key
        if settings.ai_api_key:
            h["Authorization"] = f"Bearer {settings.ai_api_key}"
        return h

    def _request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        """AI 서버 요청 단일 진입점 — 서킷브레이커로 감싼다.

        서버 장애(5xx·연결 예외) 시 연속 실패 임계 도달하면 open → read 180s 대기 회피.
        **4xx는 서버 장애가 아니므로 서킷 트립하지 않는다**(비식별 거부 400 등 — 정상 응답).
        `raise_for_status()`는 호출부가 유지(브레이커 판정은 그 전에 status로 수행).
        """
        from ..circuit import CircuitOpen, breaker
        br = breaker("ai")
        if not br.allow():
            raise CircuitOpen("AI 서버 서킷 열림(연속 실패 차단)")
        try:
            r = self._client.request(method, path, **kwargs)
            (br.record_failure if r.status_code >= 500 else br.record_success)()
            return r
        except Exception:
            br.record_failure()
            raise

    def predict_readmission(
        self,
        *,
        age: int,
        sex: str,
        diagnoses: list[str],
        length_of_stay: int,
        procedures: list[str] | None = None,
        previous_admissions: int | None = None,
        comorbidities: list[str] | None = None,
    ) -> Any:
        """30일 재입원 위험도 (HOSPITAL Score). 필드명은 HIS 정본 기준."""
        pd: dict[str, Any] = {
            "age": age, "sex": sex, "diagnoses": diagnoses, "lengthOfStay": length_of_stay,
        }
        if procedures is not None:
            pd["procedures"] = procedures
        if previous_admissions is not None:
            pd["previousAdmissions"] = previous_admissions
        if comorbidities is not None:
            pd["comorbidities"] = comorbidities
        # 실제 계약: {"patient_data": {...}} (참조문서 미기재)
        r = self._request("POST", "/api/medical/predict/readmission",
                          json={"patient_data": pd}, headers=self._headers())
        r.raise_for_status()
        return r.json()

    def predict_complication(
        self,
        *,
        age: int,
        sex: str,
        diagnosis: str,
        procedure: str | None = None,
        comorbidities: list[str] | None = None,
        vitals: dict | None = None,
        labs: dict | None = None,
    ) -> Any:
        pd: dict[str, Any] = {"age": age, "sex": sex}
        for k, v in {"procedure": procedure, "comorbidities": comorbidities, "vitals": vitals, "labs": labs}.items():
            if v is not None:
                pd[k] = v
        # complication 계약: patient_data + diagnosis(최상위)
        r = self._request("POST", "/api/medical/predict/complication",
                          json={"patient_data": pd, "diagnosis": diagnosis}, headers=self._headers())
        r.raise_for_status()
        return r.json()

    def chat(self, messages: list[dict], model: str | None = None) -> str:
        """LLM 챗(단일 응답) — **OpenAI 호환 `/v1/chat/completions`**.

        식약처 LLM 가이드라인 §11은 "제조사가 고정한 호출값" 기재를 요구하고, [표7-7]은 출력
        비결정성의 위험통제로 추론 파라미터 보수적 고정을 요구한다. 구 `/api/chat`은 서버 기본값을
        써서 **트윈이 파라미터를 지정할 수 없었고**(AI 서버 회신 R3) 실제로 비결정적이었다.
        → `/v1`로 전환하고 `settings.ai_chat_*`를 명시 전송한다.

        **결정성은 `seed` 고정으로 얻는다**(temperature=0이 아님 — 프로덕션 실측):
        `temperature=0`은 결정적이지만 qwen2.5가 한국어→중국어로 새고 JSON 배열을 닫지 않아
        `cautions`/`guidance`가 통째로 유실됐다([표7-2] 임상 중요정보 누락). `temp=0.2 + seed`는
        3회 반복 완전 동일하면서 구조·언어가 안정적이다. 값 변경 시 **재실측 필수**.

        응답은 OpenAI 형식(`choices[0].message.content`)을 우선 파싱하되, 구형 Ollama 형식도
        폴백 유지(서버 롤백 대비·무회귀). `finish_reason == "length"`는 max_tokens 잘림이므로
        경고 로깅한다 — 임상 중요정보가 조용히 누락되는 [표7-2] 경로이기 때문.
        (스트리밍은 `choices[0].delta` 형식이나 트윈은 챗 스트리밍 미사용 — 도입 시 여기 확장.)
        """
        body = {
            "model": model or settings.ai_chat_model,
            "messages": messages,
            "stream": False,
            "temperature": settings.ai_chat_temperature,
            "top_p": settings.ai_chat_top_p,
            "seed": settings.ai_chat_seed,
            "max_tokens": settings.ai_chat_max_tokens,
        }
        r = self._request("POST", "/v1/chat/completions", json=body, headers=self._headers())
        r.raise_for_status()
        j = r.json()
        choice = (j.get("choices") or [{}])[0]
        if choice.get("finish_reason") == "length":
            log.warning("LLM 응답이 max_tokens(%s)에서 잘림 — 임상 정보 누락 가능",
                        settings.ai_chat_max_tokens)
        content = (choice.get("message") or {}).get("content")
        if content:
            return content
        # 폴백: 구형 Ollama(/api/chat) 응답 형식
        return ((j.get("message") or {}).get("content") or j.get("response")
                or j.get("answer") or j.get("content") or "")

    @staticmethod
    def inference_manifest() -> dict[str, Any]:
        """추론 고정값 매니페스트 — 허가신청서 §11(제어 로직·파라미터)·§12(상용 LLM 버전) 기재용.

        `prompts.manifest()`(프롬프트 버전)와 짝을 이루는 런타임 사실 보고. 값 변경은
        PCCP §1.1 L5(파라미터)·L1(모델) 판단 대상."""
        return {
            "endpoint": "/v1/chat/completions",
            "model": settings.ai_chat_model,
            "model_digest": settings.ai_chat_model_digest,   # §12 상용 LLM 버전 고정
            "temperature": settings.ai_chat_temperature,
            "top_p": settings.ai_chat_top_p,
            "seed": settings.ai_chat_seed,
            "max_tokens": settings.ai_chat_max_tokens,
        }

    def model_routing(self) -> Any:
        """AI 서버 라우팅 조회 — `GET /api/models/routing`(회신 R2/Q4·digest 변화 감지).
        서버 미지원(404 등) 시 None. 경로별 모델·digest 매핑을 반환(구조는 서버 계약)."""
        try:
            r = self._request("GET", "/api/models/routing", headers=self._headers())
            return r.json() if r.status_code == 200 else None
        except Exception:  # noqa: BLE001
            return None

    @staticmethod
    def _digest_for_model(routing: dict, model: str) -> str | None:
        """라우팅 응답에서 특정 model의 digest를 찾는다(실측 계약 기반).

        **1순위: `models` 맵**(모델명→digest·38종, AI 서버 v2.124.17 신설) — 간접 추론 없이 직접 대조.
        폴백: `routes` 순회(구버전). ※ `/v1/chat/completions`는 `model=None`(호출자 명시)이라 그 경로엔
        digest가 없어, 폴백 시엔 같은 모델을 쓰는 다른 경로에서 찾는다."""
        models = routing.get("models")
        if isinstance(models, dict) and models.get(model):
            return models[model]
        for v in (routing.get("routes") or {}).values():
            if not isinstance(v, dict):
                continue
            if v.get("model") == model and v.get("digest"):
                return v["digest"]
            for step in (v.get("pipeline") or []):      # 파이프라인 단계도 탐색
                if isinstance(step, dict) and step.get("model") == model and step.get("digest"):
                    return step["digest"]
        return None

    def check_chat_model_drift(self) -> dict[str, Any]:
        """고정 digest(`ai_chat_model_digest`) ↔ 라이브 라우팅 digest 대조.

        일치=고정 유지, 불일치=**모델 교체([표8-1] 변경 판단 대상)** → 경고. digest 미확정·서버
        미지원 시 `status="unknown"`. 폴링 통합(요청 ③)의 판정 코어. PHI 무관·조회 전용.
        서버 note의 "판본 3요소"(digest+태그+엔진 버전) 중 엔진 버전도 함께 보고한다."""
        expected = settings.ai_chat_model_digest
        if not expected:
            return {"status": "unknown", "reason": "expected digest 미설정"}
        routing = self.model_routing()
        if not routing:
            return {"status": "unknown", "reason": "라우팅 API 미응답"}
        live = self._digest_for_model(routing, settings.ai_chat_model)
        engine = routing.get("engine") or {}
        base = {"model": settings.ai_chat_model,
                "engine": f"{engine.get('name')}/{engine.get('version')}" if engine else None,
                "server_version": routing.get("server_version")}
        if live is None:
            return {**base, "status": "unknown", "reason": "라우팅에 해당 모델 digest 부재"}
        if live != expected:
            log.warning("AI chat 모델 digest 드리프트: expected=%s live=%s ([표8-1] 변경 판단 대상)",
                        expected, live)
            return {**base, "status": "drift", "expected": expected, "live": live}
        return {**base, "status": "match", "digest": expected}

    def rag_index(self, doc_id: str, text: str, metadata: dict | None = None) -> Any:
        """문서 색인. /api/rag/index {id,text,metadata}."""
        r = self._request("POST", "/api/rag/index",
                          json={"id": doc_id, "text": text, "metadata": metadata or {}},
                          headers=self._headers())
        r.raise_for_status()
        return r.json()

    def rag_search(self, query: str, top_k: int = 8, filter: dict | None = None) -> Any:  # noqa: A002
        """벡터 검색 → results(+metadata). /api/rag/search.
        filter(owner/ns 등) — AI 서버 v2.87.0+ 서버측 metadata 필터(개인별 격리)."""
        body: dict = {"query": query, "top_k": top_k}
        if filter:
            body["filter"] = filter
        r = self._request("POST", "/api/rag/search", json=body, headers=self._headers())
        r.raise_for_status()
        return r.json()

    def rag_delete(self, doc_id: str) -> Any:
        r = self._request("DELETE", f"/api/rag/document/{doc_id}", headers=self._headers())
        return r.json() if r.status_code < 500 else {"ok": False}

    def drug_interactions(self, drugs: list[str]) -> Any:
        """약물 상호작용 검사. /api/medical/drug-interactions {drugs:[≥2]}."""
        r = self._request("POST", "/api/medical/drug-interactions", json={"drugs": drugs}, headers=self._headers())
        r.raise_for_status()
        return r.json()

    def dur_check(self, drugs: list[str], age: int | None = None, pregnant: bool = False) -> Any:
        """처방 약물 DUR 점검(7유형) — 식약처 DUR 정본 미러. /api/medical/dur/check.
        body: {drugs[], age?, pregnant?} → {contraindications[], elderly_warnings[], duplicate_therapy[],
        age_warnings[], has_contraindication, has_warning, dur_types_checked[], disclaimer}."""
        body: dict = {"drugs": drugs, "pregnant": pregnant}
        if age is not None:
            body["age"] = age
        r = self._request("POST", "/api/medical/dur/check", json=body, headers=self._headers())
        r.raise_for_status()
        return r.json()

    def predict_adverse_drug(self, medications: list[str], patient_info: dict | None = None) -> Any:
        """약물 부작용(ADR) 위험 예측(LLM 자문). /api/medical/predict/adverse-drug.
        body: {medications[], patient_info?} → {prediction{response}, model, ...}."""
        body: dict = {"medications": medications}
        if patient_info:
            body["patient_info"] = patient_info
        r = self._request("POST", "/api/medical/predict/adverse-drug", json=body, headers=self._headers())
        r.raise_for_status()
        return r.json()

    def medical_reference(self, question: str) -> Any:
        """의학 지식 RAG 질의 → 근거 답변. /api/medical/reference (P5-6 임상 지식)."""
        r = self._request("POST", "/api/medical/reference",
                          json={"query": question, "question": question}, headers=self._headers())
        r.raise_for_status()
        return r.json()

    def medical_law_ask(self, question: str) -> Any:
        """의료법 RAG 질의(법령 3단비교 + 고시 벡터검색). /api/medical-law/ask.
        → {answer, citations[], legal_basis, rag_used, disclaimer, model}. 거버넌스/규제 자문(비PHI)."""
        r = self._request("POST", "/api/medical-law/ask", json={"question": question}, headers=self._headers())
        r.raise_for_status()
        return r.json()

    def organ_mesh_submit(self, pixels_url: str, mode: str = "fast", roi: str = "lung") -> Any:
        """R2 C단계: 비식별 NIfTI.gz 서명URL → 장기 메시(glTF) 비동기 잡 제출.
        POST /api/vision/medical/organ-mesh {pixels_url, mode, roi} → 202 {job_id, poll_url, status}."""
        r = self._request("POST", "/api/vision/medical/organ-mesh",
                          json={"pixels_url": pixels_url, "mode": mode, "roi": roi}, headers=self._headers())
        r.raise_for_status()
        return r.json()

    def organ_mesh_poll(self, job_id: str) -> Any:
        """R2 C단계 잡 폴링. GET /api/vision/medical/organ-mesh/{job_id}
        → {status, mesh_url(presigned glTF, done 시), meta{organs,faces,seconds}}."""
        r = self._request("GET", f"/api/vision/medical/organ-mesh/{job_id}", headers=self._headers())
        r.raise_for_status()
        return r.json()

    def cardiac_ep_submit(self, pixels_url: str, hr: float | None = None,
                          conditions: list[str] | None = None) -> Any:
        """R3 심장 EP: 비식별 NIfTI.gz 서명URL → 표면 활성화맵(glTF _LAT)+12-lead ECG 비동기 잡.
        POST /api/medical/cardiac-ep {pixels_url, hr?, conditions?[lbbb/rbbb/lvh/rvh/lqts]} → 202."""
        body: dict = {"pixels_url": pixels_url}
        if hr:
            body["hr"] = hr
        if conditions:
            body["conditions"] = conditions
        r = self._request("POST", "/api/medical/cardiac-ep", json=body, headers=self._headers())
        r.raise_for_status()
        return r.json()

    def cardiac_ep_poll(self, job_id: str) -> Any:
        """R3 잡 폴링. GET /api/medical/cardiac-ep/{job_id}
        → {status, mesh_url(glTF _LAT, done 시), ecg{leads,fs_hz,duration_ms}, meta}."""
        r = self._request("GET", f"/api/medical/cardiac-ep/{job_id}", headers=self._headers())
        r.raise_for_status()
        return r.json()

    def vision_structured(self, image_bytes: bytes, modality: str, body_part: str = "") -> Any:
        """구조화 영상 판독(BI-RADS/Lung-RADS). /api/vision/medical/structured-report."""
        files = {"image": ("scan.jpg", image_bytes, "image/jpeg")}
        data = {"modality": modality, "body_part": body_part, "language": "ko"}
        headers = {k: v for k, v in self._headers().items() if k != "Content-Type"}
        r = self._request("POST", "/api/vision/medical/structured-report", files=files, data=data, headers=headers)
        r.raise_for_status()
        return r.json()

    def vision_compare(self, current_bytes: bytes, prior_bytes: bytes, modality: str,
                       body_part: str = "", clinical_info: str = "") -> Any:
        """비교 판독(현재 vs 이전). /api/vision/medical/report (current_image·prior_image)."""
        files = {"current_image": ("cur.jpg", current_bytes, "image/jpeg"),
                 "prior_image": ("pri.jpg", prior_bytes, "image/jpeg")}
        data = {"modality": modality, "body_part": body_part, "clinical_info": clinical_info, "language": "ko"}
        headers = {k: v for k, v in self._headers().items() if k != "Content-Type"}
        r = self._request("POST", "/api/vision/medical/report", files=files, data=data, headers=headers)
        r.raise_for_status()
        return r.json()

    def vision_precheck(self, image_bytes: bytes, modality: str = "") -> Any:
        """E5 영상 사전검증 — 품질(노출·해상도·블러)+분류(모달리티·부위·의료영상 여부).
        /api/vision/medical/precheck → {classification{modality,body_part,...}, quality{issues[],...}, is_medical}."""
        files = {"image": ("scan.jpg", image_bytes, "image/jpeg")}
        data = {"modality": modality, "language": "ko"}
        headers = {k: v for k, v in self._headers().items() if k != "Content-Type"}
        r = self._request("POST", "/api/vision/medical/precheck", files=files, data=data, headers=headers)
        r.raise_for_status()
        return r.json()

    def vision_dual_read(self, image_bytes: bytes, modality: str, body_part: str = "",
                         clinical_info: str = "") -> Any:
        """E5 이중판독 — MedGemma 1차+2차 모델 독립 판독 + 비교. /api/vision/medical/dual-read
        → {primary_read{findings}, secondary_read{...}, comparison{dual_read_complete, disclaimer}}."""
        files = {"image": ("scan.jpg", image_bytes, "image/jpeg")}
        data = {"modality": modality, "body_part": body_part, "clinical_info": clinical_info, "language": "ko"}
        headers = {k: v for k, v in self._headers().items() if k != "Content-Type"}
        r = self._request("POST", "/api/vision/medical/dual-read", files=files, data=data, headers=headers)
        r.raise_for_status()
        return r.json()

    def clinical_translate(self, text: str) -> Any:
        """영문 임상 텍스트 → 한국어 번역. /api/medical/clinical/translate
        → {translation, model, tokens, duration_ms}. (폴백: AI v2.106.1+ vision은 language=ko 네이티브 한글 — 구버전/영어 잔존 시 재번역용)."""
        r = self._request("POST", "/api/medical/clinical/translate", json={"text": text}, headers=self._headers())
        r.raise_for_status()
        return r.json()

    def medical_explain(self, diagnosis: str) -> Any:
        """진단(비식별)→환자 설명/가이드 생성. /api/medical/explain (P5-2 아바타)."""
        r = self._request("POST", "/api/medical/explain", json={"diagnosis": diagnosis}, headers=self._headers())
        r.raise_for_status()
        return r.json()

    def physiology(self, payload: dict) -> Any:
        """werub-physio-v1 다계통 생리 시뮬(A단계). /api/medical/physiology (동기).
        body: {age,sex,conditions[],vitals{...},meds[],egfr,horizon_sec,tick_ms} (비식별 강제 — name/mrn 400).
        → {series{hr,map,sbp,dbp,rr,spo2,glucose_mgdl,cardiac_output_lmin}, drug_response[], coupling[], disclaimer}."""
        r = self._request("POST", "/api/medical/physiology", json=payload, headers=self._headers())
        r.raise_for_status()
        return r.json()

    def physiology_stream(self, payload: dict):
        """werub-physio-v1 생리 NDJSON 스트림(아바타 라이브 틱). /api/medical/physiology/stream.
        라인별 파싱 dict yield: meta(1) → {type:'frame',i,t,values{hr,map,sbp,dbp,rr,spo2,glucose_mgdl,...}}(N) → done.
        동기 제너레이터(StreamingResponse가 스레드풀 반복). 입력 동일(비식별 — name/mrn 미전송).

        스트림은 context manager라 `_request` 미경유 — 서킷 판정은 **진입(raise_for_status)** 시점만
        적용(연결 성공=success·진입 실패=failure). 스트림 도중 끊김은 부분 데이터라 판정에서 제외."""
        import json as _json

        from ..circuit import CircuitOpen, breaker
        br = breaker("ai")
        if not br.allow():
            raise CircuitOpen("AI 서버 서킷 열림(연속 실패 차단)")
        try:
            with self._client.stream("POST", "/api/medical/physiology/stream",
                                     json=payload, headers=self._headers()) as r:
                r.raise_for_status()
                br.record_success()
                for line in r.iter_lines():
                    line = (line or "").strip()
                    if not line:
                        continue
                    try:
                        yield _json.loads(line)
                    except (ValueError, TypeError):
                        continue
        except Exception:
            br.record_failure()
            raise

    def vision_analyze(self, image_bytes: bytes, modality: str, body_part: str = "",
                       clinical_info: str = "", filename: str = "scan.jpg", content_type: str = "image/jpeg") -> Any:
        files = {"image": (filename, image_bytes, content_type)}  # 확장자·content-type 명시(415 방지)
        data = {"modality": modality, "body_part": body_part, "clinical_info": clinical_info, "language": "ko"}
        headers = {k: v for k, v in self._headers().items() if k != "Content-Type"}
        r = self._request("POST", "/api/vision/medical/analyze", files=files, data=data, headers=headers)
        r.raise_for_status()
        return r.json()

    def ping(self) -> bool:
        # /api/health는 Bearer(sk) 전용이라 med-key로는 401 → med-key 동작 확인용
        # 엔드포인트(/api/medical/usage)로 헬스 판정.
        # ※ 서킷브레이커 미경유(의도): 헬스체크가 서킷 상태와 독립이어야 함 —
        #    ping 실패가 서킷을 트립하거나, 서킷 open이 ping을 막으면(복구 판정 불가) 안 됨. HIS.ping 동일.
        try:
            r = self._client.get("/api/medical/usage", headers=self._headers(), timeout=8.0)
            return r.status_code == 200
        except Exception:  # noqa: BLE001
            return False
