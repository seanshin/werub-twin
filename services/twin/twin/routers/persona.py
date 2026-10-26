"""페르소나 가상 환자 (P5-5, PatientSim 개념) — 교육/QA용 롤플레이.

★ 실제 환자 아님(합성 페르소나). PHI 없음. 의료 교육·문진 훈련·QA 테스트베드.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..clients.ai import AIClient
from ..errors import ext_error

router = APIRouter(prefix="/api/v1/persona", tags=["persona"])

_PERSONAS = {
    "anxious": "불안하고 걱정이 많으며 질문을 되묻는",
    "stoic": "과묵하고 통증을 축소해 말하는",
    "elderly": "고령으로 귀가 어둡고 설명을 천천히 이해하는",
    "talkative": "수다스럽고 본론에서 자주 벗어나는",
    "skeptical": "의료진을 의심하고 검사를 꺼리는",
}


@router.get("/list")
def personas() -> dict:
    return {"data": [{"id": k, "trait": v} for k, v in _PERSONAS.items()], "meta": {}}


class PersonaChat(BaseModel):
    persona: str = "anxious"
    scenario: str = ""
    history: list[dict] = []
    message: str


@router.post("/chat")
def persona_chat(req: PersonaChat) -> dict:
    if not req.message.strip():
        raise HTTPException(status_code=422, detail={"error": {"code": "EMPTY", "message": "메시지 필요"}})
    trait = _PERSONAS.get(req.persona, req.persona)
    # 프롬프트 정본·버전은 `twin/prompts.py`에서 형상관리(신청서 §11·[표8-6] 변경 추적).
    from ..prompts import PERSONA as _PERSONA_PROMPT
    system = _PERSONA_PROMPT.text.format(trait=trait, scenario=req.scenario or "일반 외래 초진")
    msgs = [{"role": "system", "content": system}]
    for h in (req.history or [])[-8:]:
        if h.get("role") in ("user", "assistant") and h.get("content"):
            msgs.append({"role": h["role"], "content": h["content"]})
    msgs.append({"role": "user", "content": req.message})
    try:
        reply = AIClient().chat(msgs)
    except Exception as e:  # noqa: BLE001
        raise ext_error("AI_ERROR", e)
    return {"data": {"reply": reply, "persona": req.persona,
                     "disclaimer": "교육용 가상 환자 · 실제 환자/PHI 아님"},
            "meta": {"source": "AI chat roleplay", "stored": False,
                     "promptVersion": _PERSONA_PROMPT.ref}}
