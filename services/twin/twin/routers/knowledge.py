"""임상 지식 질의 (P5-6 부분 — 공유 의학 KB RAG).

AI서버 /api/medical/reference(벡터검색+LLM 근거 답변) 활용.
★ 의료진 개인 자료 업로드 RAG(소유자 격리)는 AI서버 rag/index 격리·ask 안정화 후(보류).
"""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..clients.ai import AIClient
from ..errors import ext_error
from ..db import get_db
from ..models import Twin

router = APIRouter(prefix="/api/v1/knowledge", tags=["knowledge"])

# 트윈 업로드 문서 네임스페이스 (서버 기존 docs와 분리 — search 결과를 호출측에서 필터)
_NS = "twin-kb"


class AskReq(BaseModel):
    question: str


@router.post("/ask")
def knowledge_ask(req: AskReq) -> dict:
    """임상 질문 → 의학 지식 RAG 근거 답변. (공유 KB · 비PHI 질의 권장)"""
    if not req.question.strip():
        raise HTTPException(status_code=422, detail={"error": {"code": "EMPTY", "message": "질문 필요"}})
    try:
        res = AIClient().medical_reference(req.question)
    except Exception as e:  # noqa: BLE001
        raise ext_error("AI_ERROR", e)
    answer = next((res.get(k) for k in ("answer", "content", "result", "text") if isinstance(res.get(k), str)), None)
    return {"data": {"question": req.question, "answer": answer,
                     "sources": res.get("sources") or res.get("references"),
                     "disclaimer": res.get("disclaimer", "AI 참고용 · 진단 아님")},
            "meta": {"source": "AI medical/reference (grounded RAG)", "stored": False}}


# ── 조직 지식베이스(업로드 문서 RAG) — P5-6 실현 ──
class DocReq(BaseModel):
    title: str
    text: str


def _scoped_owner(x_twin_user: str | None, scope: str) -> str:
    """개인 스코프는 uid가 격리키 → 필수(부재 시 401, 공유 'org' 버킷 폴백 차단).
    팀 스코프는 ns(team:dept)가 경계라 uid 부재 허용('org')."""
    uid = (x_twin_user or "").strip()
    if scope != "team" and not uid:
        raise HTTPException(status_code=401, detail={"error": {
            "code": "USER_REQUIRED", "message": "개인 지식베이스는 X-Twin-User 헤더 필요"}})
    return uid or "org"


def _dept(x_twin_dept: str | None) -> str:
    from ..config import settings
    return (x_twin_dept or settings.knowledge_default_dept).strip() or settings.knowledge_default_dept


def _ns_for(scope: str, dept: str) -> str:
    """X7: scope=team이면 팀 ns(dept 경계), 아니면 개인 ns(twin-kb)."""
    return f"team:{dept}" if scope == "team" else _NS


@router.post("/docs")
def upload_doc(req: DocReq, db: Session = Depends(get_db),
               scope: str = "personal",
               x_twin_user: str | None = Header(default=None),
               x_twin_dept: str | None = Header(default=None)) -> dict:
    """문서 업로드 → 색인. 개인(uid 격리) 또는 팀(dept 공유, X7)."""
    if not req.text.strip():
        raise HTTPException(status_code=422, detail={"error": {"code": "EMPTY", "message": "본문 필요"}})
    owner = _scoped_owner(x_twin_user, scope)
    dept = _dept(x_twin_dept)
    ns = _ns_for(scope, dept)
    doc_id = f"twinkb-{int(time.time() * 1000)}"
    try:
        AIClient().rag_index(doc_id, req.text, {"ns": ns, "owner": owner, "title": req.title})
    except Exception as e:  # noqa: BLE001
        raise ext_error("AI_RAG_ERROR", e)
    db.add(Twin(twin_id=doc_id, twin_type="knowledge_doc", model="kb.v1", name=req.title,
                current_state={"title": req.title, "ns": ns, "owner": owner, "scope": scope,
                               "dept": dept if scope == "team" else None, "chars": len(req.text)},
                data_sources=["upload"], relations=[]))
    db.commit()
    return {"data": {"docId": doc_id, "title": req.title, "owner": owner, "scope": scope, "ns": ns},
            "meta": {"ns": ns}}


@router.get("/docs")
def list_docs(db: Session = Depends(get_db), scope: str = "personal",
              x_twin_user: str | None = Header(default=None),
              x_twin_dept: str | None = Header(default=None)) -> dict:
    owner = _scoped_owner(x_twin_user, scope)
    dept = _dept(x_twin_dept)
    ns = _ns_for(scope, dept)
    rows = db.execute(select(Twin).where(Twin.twin_type == "knowledge_doc")).scalars().all()
    if scope == "team":
        sel = [r for r in rows if (r.current_state or {}).get("ns") == ns]  # 팀원 읽기(owner 무관)
    else:
        sel = [r for r in rows if (r.current_state or {}).get("owner") == owner
               and (r.current_state or {}).get("ns") == _NS]
    return {"data": [{"docId": r.twin_id, **(r.current_state or {})} for r in sel],
            "meta": {"count": len(sel), "owner": owner, "scope": scope, "ns": ns}}


@router.post("/docs/ask")
def docs_ask(req: AskReq, scope: str = "personal",
             x_twin_user: str | None = Header(default=None),
             x_twin_dept: str | None = Header(default=None)) -> dict:
    """업로드 문서 근거 검색 — 개인(owner+ns) 또는 팀(ns=team:dept) 격리.
    AI 서버 metadata 필터 + 호출측 재필터(안전망·무회귀)."""
    owner = _scoped_owner(x_twin_user, scope)
    dept = _dept(x_twin_dept)
    ns = _ns_for(scope, dept)
    flt = {"ns": ns} if scope == "team" else {"$and": [{"owner": owner}, {"ns": _NS}]}
    try:
        res = AIClient().rag_search(req.question, top_k=20, filter=flt)
    except Exception as e:  # noqa: BLE001
        raise ext_error("AI_RAG_ERROR", e)
    # 호출측 재필터(서버 필터 안전망 — dept 경계 교차 누출 차단)
    def _ok(m: dict) -> bool:
        if scope == "team":
            return m.get("ns") == ns
        return m.get("ns") == _NS and m.get("owner") == owner
    hits = [r for r in (res.get("results") or []) if _ok(r.get("metadata") or {})][:5]
    passages = [{"title": (h.get("metadata") or {}).get("title"), "score": h.get("score"),
                 "text": h.get("text")} for h in hits]
    return {"data": {"question": req.question, "passages": passages, "owner": owner,
                     "scope": scope, "note": "팀 공유 근거" if scope == "team" else "내 문서 근거(의료진별 격리)"},
            "meta": {"matched": len(passages), "source": f"twin-kb ({ns} filter)"}}


@router.delete("/docs/{doc_id}")
def delete_doc(doc_id: str, db: Session = Depends(get_db),
               x_twin_user: str | None = Header(default=None)) -> dict:
    """삭제는 업로더(owner)만 — 팀 문서도 동일(팀 reader는 403, F4). uid 필수(익명 'org' 삭제 차단)."""
    owner = _scoped_owner(x_twin_user, "personal")   # 삭제는 신원 필수
    t = db.get(Twin, doc_id)
    if t and (t.current_state or {}).get("owner") != owner:
        raise HTTPException(status_code=403, detail={"error": {"code": "FORBIDDEN", "message": "업로더만 삭제"}})
    AIClient().rag_delete(doc_id)
    if t:
        db.delete(t)
        db.commit()
    return {"data": {"deleted": doc_id}, "meta": {}}
