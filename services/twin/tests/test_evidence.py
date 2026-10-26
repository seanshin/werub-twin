"""X7 근거 결합 cite() 단위 분기 — 비활성·빈키워드·dict/str 소스·출처부재·AI오류. 비PHI."""


def test_cite_disabled_returns_empty(client, monkeypatch):
    from twin import evidence
    from twin.config import settings
    monkeypatch.setattr(settings, "evidence_enabled", False)
    assert evidence.cite(["당뇨"]) == []


def test_cite_empty_or_invalid_keywords(client):
    from twin import evidence
    assert evidence.cite([]) == []
    assert evidence.cite([None, "", 123]) == []          # 유효 문자열 0 → 빈 배열


def test_cite_dict_sources_mapped_and_truncated(client, monkeypatch):
    from twin import evidence
    from twin.clients.ai import AIClient
    monkeypatch.setattr(AIClient, "medical_reference", lambda self, q: {
        "sources": [{"title": "ESC 2021", "url": "http://e", "text": "g" * 500},
                    {"name": "KDIGO", "doi": "10.x", "snippet": "ckd"}]})
    out = evidence.cite(["고혈압-dict"], max_items=3)
    assert out[0]["title"] == "ESC 2021" and out[0]["source"] == "http://e"
    assert len(out[0]["snippet"]) == 200                 # [:200] 절단
    assert out[1]["title"] == "KDIGO" and out[1]["source"] == "10.x"


def test_cite_str_sources(client, monkeypatch):
    from twin import evidence
    from twin.clients.ai import AIClient
    monkeypatch.setattr(AIClient, "medical_reference", lambda self, q: {"references": ["출처A", "출처B"]})
    out = evidence.cite(["str-source"])
    assert out[0] == {"title": "출처A", "source": None, "snippet": None}


def test_cite_no_sources_returns_empty_not_answer_text(client, monkeypatch):
    """[표7-1] 회귀 고정 — sources 부재 시 LLM 답변 본문을 '근거'로 승격하지 않는다.

    구버전은 answer 200자를 {title:"AI 근거 요약", source:None}로 삽입 → 웹이
    '근거: [1] AI 근거 요약'으로 렌더했다(출처 없는 생성 텍스트의 근거 표시).
    """
    from twin import evidence
    from twin.clients.ai import AIClient
    for payload in ({"answer": "핵심 근거 " * 50}, {"content": "본문"}, {"text": "본문"}, {}):
        monkeypatch.setattr(AIClient, "medical_reference", lambda self, q, p=payload: p)
        assert evidence.cite([f"no-src-{list(payload)}"]) == []


def test_cite_drops_untitled_and_blank_sources(client, monkeypatch):
    """제목 없는 dict·공백 str 출처는 제외 — 빈 '[n] ' 근거 렌더 방지."""
    from twin import evidence
    from twin.clients.ai import AIClient
    monkeypatch.setattr(AIClient, "medical_reference", lambda self, q: {
        "sources": [{"url": "http://e", "text": "제목 없음"},   # title/name 부재 → 제외
                    {"title": "ESC 2021", "url": "http://x"}]})
    out = evidence.cite(["untitled-src"])
    assert [c["title"] for c in out] == ["ESC 2021"]

    monkeypatch.setattr(AIClient, "medical_reference", lambda self, q: {"references": ["  ", "출처B"]})
    assert [c["title"] for c in evidence.cite(["blank-str-src"])] == ["출처B"]


def test_cite_ai_error_returns_empty(client, monkeypatch):
    from twin import evidence
    from twin.clients.ai import AIClient

    def boom(self, q):
        raise RuntimeError("AI down")
    monkeypatch.setattr(AIClient, "medical_reference", boom)
    assert evidence.cite(["error-case"]) == []


def test_cite_filters_low_confidence_sources(client, monkeypatch):
    """[표7-1] 오인용 회귀 — **confidence(코사인) 임계** 미만 근거는 제외.

    프로덕션 실측(2026-07-21): 임상 0.503~0.715 vs 무의미 0.402~0.474 → 임계 0.49로 완전 분리.
    relevance(RRF 순위 점수)로는 무의미 입력도 1.5를 받아 분리 불가(AI 서버 S2 회신).
    """
    from twin import evidence
    from twin.clients.ai import AIClient
    monkeypatch.setattr(AIClient, "medical_reference", lambda self, q: {"sources": [
        {"title": "임상 근거", "confidence": 0.61, "relevance": 1.6},
        {"title": "무의미 노이즈", "confidence": 0.44, "relevance": 1.5},   # 임계 미만 → 제외
        {"title": "경계 통과", "confidence": 0.49, "relevance": 1.0},        # 임계 이상 → 통과
    ]})
    assert [c["title"] for c in evidence.cite(["conf-filter"])] == ["임상 근거", "경계 통과"]


def test_cite_confidence_takes_precedence_over_relevance(client, monkeypatch):
    """confidence가 있으면 relevance는 무시 — RRF 점수로 오판하지 않도록."""
    from twin import evidence
    from twin.clients.ai import AIClient
    monkeypatch.setattr(AIClient, "medical_reference", lambda self, q: {"sources": [
        {"title": "노이즈(RRF 높음)", "confidence": 0.42, "relevance": 1.7},  # relevance만 보면 통과할 것
    ]})
    assert evidence.cite(["rrf-trap"]) == []


def test_cite_filters_low_relevance_sources(client, monkeypatch):
    """구버전 폴백 — confidence 미제공 시 relevance 임계 적용."""
    from twin import evidence
    from twin.clients.ai import AIClient
    monkeypatch.setattr(AIClient, "medical_reference", lambda self, q: {"sources": [
        {"title": "관련 진료지침", "relevance": 1.6},
        {"title": "무관 근거 A", "relevance": 1.0},   # 임계 미만 → 제외
        {"title": "경계 근거", "relevance": 1.3},      # 임계 이상 → 통과
    ]})
    titles = [c["title"] for c in evidence.cite(["relevance-filter"])]
    assert titles == ["관련 진료지침", "경계 근거"]      # 무관 A 제외


def test_cite_passes_when_relevance_absent(client, monkeypatch):
    """relevance 필드 부재(구버전/폴백) → 무필터 통과(무회귀)."""
    from twin import evidence
    from twin.clients.ai import AIClient
    monkeypatch.setattr(AIClient, "medical_reference", lambda self, q: {"sources": [
        {"title": "출처 A"}, {"title": "출처 B"}]})
    assert [c["title"] for c in evidence.cite(["no-relevance"])] == ["출처 A", "출처 B"]


def test_cite_max_items_applied_after_relevance_filter(client, monkeypatch):
    """max_items는 관련성 필터 후 적용 — 무관 근거가 상위를 점유해 관련 근거를 밀어내지 않음."""
    from twin import evidence
    from twin.clients.ai import AIClient
    monkeypatch.setattr(AIClient, "medical_reference", lambda self, q: {"sources": [
        {"title": "무관1", "relevance": 0.9}, {"title": "무관2", "relevance": 1.0},
        {"title": "관련1", "relevance": 1.5}, {"title": "관련2", "relevance": 1.4}]})
    titles = [c["title"] for c in evidence.cite(["order"], max_items=2)]
    assert titles == ["관련1", "관련2"]      # 무관이 상위여도 관련 2개 확보
