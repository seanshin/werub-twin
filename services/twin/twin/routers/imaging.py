"""의료영상 AI 판독 (PACS Orthanc + WeRU.B MedGemma).

★ 영상은 PHI. 온디맨드(렌더+AI) · 트윈 미저장 · 접근 감사 — 하이브리드.
환자명 등 DICOM PHI 태그는 목록에서 제외(스터디UID·모달리티·날짜·설명만).
"""
from __future__ import annotations

import ipaddress
import logging
import re
from urllib.parse import urlparse

import httpx
from fastapi import APIRouter, Header, HTTPException, Query
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel

from ..clients.ai import AIClient
from ..clients.his import HISClient
from ..clients.orthanc import OrthancClient
from ..config import settings
from ..errors import ext_error

router = APIRouter(prefix="/api/v1/imaging", tags=["imaging"])
audit = logging.getLogger("twin.audit")
log = logging.getLogger("twin.imaging")
_JOB_RE = re.compile(r"^[A-Za-z0-9_-]{4,64}$")
_DONE = {"done", "completed", "success"}


def _mesh_url_allowed(url: str) -> bool:
    """C1: AI가 반환한 mesh_url의 SSRF 가드 — https + 허용 호스트(AI base·객체스토리지) + 사설/메타데이터 IP 차단.
    AI 침해/응답 변조로 트윈을 내부망(orthanc·redis·169.254 메타데이터) 프록시로 악용하는 것을 차단."""
    try:
        p = urlparse(url)
    except (ValueError, TypeError):
        return False
    if p.scheme != "https" or not p.hostname:
        return False
    host = p.hostname.lower()
    # IP 리터럴이면 사설/루프백/링크로컬/예약 대역 차단
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return False
    except ValueError:
        pass  # 호스트명 — allowlist 검사
    allow = {h.strip().lower() for h in settings.mesh_url_allow_hosts.split(",") if h.strip()}
    ai_host = (urlparse(settings.ai_base_url).hostname or "").lower()
    if ai_host:
        allow.add(ai_host)
    return any(host == a or host.endswith("." + a) for a in allow)

# 서명 토큰 전용 라우터(API키 _auth 우회 — HMAC 토큰이 인증). main.py에서 별도 등록.
mesh_public_router = APIRouter(prefix="/api/v1/imaging", tags=["imaging-mesh"])


@router.post("/{study_uid}/stage-mesh")
def stage_mesh(study_uid: str, x_twin_user: str | None = Header(default=None)) -> dict:
    """R2: CT 스터디 → 비식별 NIfTI.gz → HMAC 서명 URL(AI lungs PoC용). 온디맨드·감사·TTL.
    인증 필요(스테이징은 의료진 액션). 페치는 서명 토큰(GET /staged)."""
    if not settings.mesh_stage_enabled:
        raise HTTPException(status_code=404, detail={"error": {"code": "DISABLED", "message": "메시 스테이징 비활성"}})
    audit.info("PHI_ACCESS resource=PACS/study/%s endpoint=stage-mesh", study_uid)
    from ..imaging_stage import stage_ct
    res = stage_ct(study_uid)
    if res.get("error"):
        raise HTTPException(status_code=422, detail={"error": {"code": "STAGE_FAILED", "message": res["error"]}})
    return {"data": res, "meta": {"note": "비식별 NIfTI.gz(DICOM태그 미포함)·서명URL·TTL. AI가 fetch→세그→glTF",
                                  "stored": False, "ttl": True}}


@router.post("/{study_uid}/organ-mesh")
def organ_mesh(study_uid: str, mode: str = Query(default="fast", pattern="^(fast|full)$"),
               roi: str = Query(default="lung"), x_twin_user: str | None = Header(default=None)) -> dict:
    """R2 C단계: CT 스터디 → 비식별 NIfTI.gz 스테이징 → AI 장기 메시(glTF) 비동기 잡 제출(202).
    인증·감사. 결과는 pollUrl 폴링(5~10s) → done 시 meshUrl(동일출처 glTF 프록시)."""
    if not settings.mesh_stage_enabled:
        raise HTTPException(status_code=404, detail={"error": {"code": "DISABLED", "message": "메시 스테이징 비활성"}})
    audit.info("PHI_ACCESS resource=PACS/study/%s endpoint=organ-mesh", study_uid)
    from ..imaging_stage import stage_ct
    staged = stage_ct(study_uid)
    if staged.get("error"):
        raise HTTPException(status_code=422, detail={"error": {"code": "STAGE_FAILED", "message": staged["error"]}})
    try:
        job = AIClient().organ_mesh_submit(staged["url"], mode=mode, roi=roi)
    except Exception as e:  # noqa: BLE001
        raise ext_error("AI_MESH_ERROR", e)
    jid = job.get("job_id")
    if not jid:
        raise HTTPException(status_code=502, detail={"error": {"code": "AI_MESH_ERROR", "message": "job_id 없음"}})
    return {"data": {"jobId": jid, "status": job.get("status", "pending"), "mode": mode, "roi": roi,
                     "pollUrl": f"/api/v1/imaging/organ-mesh/{jid}"},
            "meta": {"note": "비동기 잡 — pollUrl 폴링(5~10s). done 시 meshUrl로 glTF 로드",
                     "stored": False, "instances": staged.get("instances")}}


@router.get("/organ-mesh/{job_id}")
def organ_mesh_status(job_id: str) -> dict:
    """R2 C단계 잡 상태 폴링 — done 시 동일출처 meshUrl 제공(S3 presigned는 미노출)."""
    if not _JOB_RE.match(job_id):
        raise HTTPException(status_code=400, detail={"error": {"code": "BAD_JOB", "message": "잘못된 job_id"}})
    try:
        j = AIClient().organ_mesh_poll(job_id)
    except Exception as e:  # noqa: BLE001
        raise ext_error("AI_MESH_ERROR", e)
    status = j.get("status")
    meta = j.get("meta") or {}
    ready = status in _DONE and bool(j.get("mesh_url"))
    return {"data": {"status": status, "ready": ready,
                     "meta": {k: meta.get(k) for k in ("organs", "faces", "geometries", "seconds", "mode", "bytes")},
                     "meshUrl": (f"/api/v1/imaging/organ-mesh/{job_id}/mesh" if ready else None)},
            "meta": {"stored": False, "note": "glTF 지오메트리만(비식별·DICOM 태그 미포함)"}}


@router.get("/organ-mesh/{job_id}/mesh")
def organ_mesh_glb(job_id: str) -> StreamingResponse:
    """R2 C단계 glTF 동일출처 프록시 — AI presigned(S3)를 트윈이 스트리밍 중계(브라우저 CORS 회피·
    presigned 미노출). 비식별 지오메트리만. AI 인증 헤더는 S3에 미전송(presigned 서명 충돌 방지)."""
    if not _JOB_RE.match(job_id):
        raise HTTPException(status_code=400, detail={"error": {"code": "BAD_JOB", "message": "잘못된 job_id"}})
    try:
        j = AIClient().organ_mesh_poll(job_id)
    except Exception as e:  # noqa: BLE001
        raise ext_error("AI_MESH_ERROR", e)
    return _gltf_proxy(j.get("mesh_url"), j.get("status"), f"organ-mesh/{job_id}")


def _gltf_proxy(url, status, label: str) -> StreamingResponse:
    """glTF 동일출처 프록시(공유) — done+url 확인·SSRF 가드·AI presigned 스트리밍 중계.
    presigned 미노출·AI 인증헤더 S3 미전송. organ-mesh·cardiac-ep 공용."""
    if status not in _DONE or not url:
        raise HTTPException(status_code=404, detail={"error": {"code": "MESH_NOT_READY", "message": "메시 미완료/부재"}})
    if not _mesh_url_allowed(str(url)):  # C1: SSRF 가드(허용 호스트·사설 IP 차단)
        log.warning("mesh_url 거부(SSRF 가드): %s", urlparse(str(url)).hostname)
        raise HTTPException(status_code=502, detail={"error": {"code": "MESH_URL_REJECTED", "message": "메시 URL 비허용"}})
    audit.info("PHI_ACCESS resource=%s endpoint=mesh-proxy", label)

    def _stream():
        with httpx.Client(timeout=httpx.Timeout(connect=10.0, read=60.0, write=30.0, pool=10.0)) as c:
            with c.stream("GET", url) as r:  # AI 헤더 미전송 — presigned 자체 인증
                r.raise_for_status()
                yield from r.iter_bytes(65536)
    return StreamingResponse(_stream(), media_type="model/gltf-binary",
                             headers={"Content-Disposition": "inline; filename=organ.glb",
                                      "Cache-Control": "no-store"})


# ── R3 심장 EP (cardiac-ep) — organ-mesh 패턴 미러링 + ECG ──
@router.post("/{study_uid}/cardiac-ep")
def cardiac_ep(study_uid: str, hr: float | None = Query(default=None, ge=20, le=220),
               conditions: str | None = Query(default=None),
               x_twin_user: str | None = Header(default=None)) -> dict:
    """R3: CT 스터디 → 비식별 NIfTI.gz 스테이징 → AI 심장 EP(표면 LAT glTF + 12-lead ECG) 잡 제출(202).
    conditions=쉼표구분(lbbb/rbbb/lvh/rvh/lqts). 인증·감사. 결과는 pollUrl 폴링."""
    if not settings.mesh_stage_enabled:
        raise HTTPException(status_code=404, detail={"error": {"code": "DISABLED", "message": "메시 스테이징 비활성"}})
    audit.info("PHI_ACCESS resource=PACS/study/%s endpoint=cardiac-ep", study_uid)
    from ..imaging_stage import stage_ct
    staged = stage_ct(study_uid)
    if staged.get("error"):
        raise HTTPException(status_code=422, detail={"error": {"code": "STAGE_FAILED", "message": staged["error"]}})
    conds = [c.strip() for c in (conditions or "").split(",") if c.strip()] or None
    try:
        job = AIClient().cardiac_ep_submit(staged["url"], hr=hr, conditions=conds)
    except Exception as e:  # noqa: BLE001
        raise ext_error("AI_CARDIAC_EP_ERROR", e)
    jid = job.get("job_id")
    if not jid:
        raise HTTPException(status_code=502, detail={"error": {"code": "AI_CARDIAC_EP_ERROR", "message": "job_id 없음"}})
    return {"data": {"jobId": jid, "status": job.get("status", "pending"),
                     "pollUrl": f"/api/v1/imaging/cardiac-ep/{jid}"},
            "meta": {"note": "비동기 잡 — pollUrl 폴링. done 시 meshUrl(_LAT glTF)+ecg(12-lead)", "stored": False}}


@router.get("/cardiac-ep/{job_id}")
def cardiac_ep_status(job_id: str) -> dict:
    """R3 잡 폴링 — done 시 동일출처 meshUrl(_LAT glTF) + 12-lead ECG + LAT meta."""
    if not _JOB_RE.match(job_id):
        raise HTTPException(status_code=400, detail={"error": {"code": "BAD_JOB", "message": "잘못된 job_id"}})
    try:
        j = AIClient().cardiac_ep_poll(job_id)
    except Exception as e:  # noqa: BLE001
        raise ext_error("AI_CARDIAC_EP_ERROR", e)
    status = j.get("status")
    ready = status in _DONE and bool(j.get("mesh_url"))
    meta = j.get("meta") or {}
    # 엔진 버전 provenance(IEC 62304 형상관리 — 어느 엔진이 임상 LAT/ECG 생성했는지). AI 응답서 통과.
    engine = j.get("engine") or meta.get("engine")
    lat_rng = {k: (j.get(k) if j.get(k) is not None else meta.get(k)) for k in ("min_ms", "max_ms")}
    return {"data": {"status": status, "ready": ready,
                     "engine": engine,                    # provenance(예: eikonal-surrogate-v1.1)
                     "meshUrl": (f"/api/v1/imaging/cardiac-ep/{job_id}/mesh" if ready else None),
                     "ecg": j.get("ecg") if ready else None,  # {leads, fs_hz, duration_ms}
                     "lat": (lat_rng if ready else None),  # min/max(없으면 None — 웹이 _LAT서 클라이언트 계산)
                     "meta": {k: meta.get(k) for k in ("vertices", "faces", "seconds", "sites", "cv_long", "cv_trans")}},
            "meta": {"stored": False, "note": "표면 LAT(_LAT 정점속성, 정점정렬)+12-lead ECG · 비식별"}}


@router.get("/cardiac-ep/{job_id}/mesh")
def cardiac_ep_glb(job_id: str) -> StreamingResponse:
    """R3 심장 표면 glTF(_LAT 임베드) 동일출처 프록시."""
    if not _JOB_RE.match(job_id):
        raise HTTPException(status_code=400, detail={"error": {"code": "BAD_JOB", "message": "잘못된 job_id"}})
    try:
        j = AIClient().cardiac_ep_poll(job_id)
    except Exception as e:  # noqa: BLE001
        raise ext_error("AI_CARDIAC_EP_ERROR", e)
    return _gltf_proxy(j.get("mesh_url"), j.get("status"), f"cardiac-ep/{job_id}")


@mesh_public_router.get("/staged/{token}")
def staged_mesh(token: str) -> Response:
    """서명 토큰으로 스테이징 NIfTI.gz 다운로드(AI 페치용). HMAC·TTL이 인증(API키 불요). 비식별 볼륨."""
    from ..imaging_stage import retrieve
    data = retrieve(token)
    if data is None:
        raise HTTPException(status_code=404, detail={"error": {"code": "STAGE_NOT_FOUND",
                            "message": "토큰 무효/만료/부재"}})
    return Response(content=data, media_type="application/gzip",
                    headers={"Content-Disposition": "attachment; filename=volume.nii.gz"})


@router.get("/patient/{patient_id}")
def patient_imaging(patient_id: str) -> dict:
    """환자 영상 차원(A4-1) — HIS DicomStudy 매핑(MRN↔studyUid)으로 환자별 영상 목록.
    온디맨드·트윈 미저장·접근 감사·동의 게이트. studyUid로 기존 /imaging 판독 경로 연결."""
    audit.info("PHI_ACCESS resource=Patient/%s endpoint=imaging-patient", patient_id)
    his = HISClient()
    try:
        v = his.twin_imaging(patient_id)
    except Exception as e:  # noqa: BLE001
        raise ext_error("HIS_IMAGING_ERROR", e)
    if v.get("status") == "consent_required":
        return {"data": {"status": "consent_required", "studies": []},
                "meta": {"note": "환자 트윈/AI 활용 동의 필요(HIS 게이트)", "stored": False}}
    studies = v.get("studies") or []
    return {"data": {"status": "ok", "studies": studies, "count": len(studies)},
            "meta": {"source": "HIS twin/imaging (on-demand)", "stored": False}}

# DICOM 모달리티 코드 → AI vision modality
_MOD = {"CR": "xray", "DX": "xray", "RF": "xray", "XA": "xray", "MG": "mammography",
        "CT": "ct", "MR": "mri", "US": "ultrasound", "OP": "fundus", "SM": "pathology"}


def _v(obj: dict, tag: str, default=None):
    return (obj.get(tag, {}).get("Value", [default]) or [default])[0]


@router.get("/studies")
def list_studies(limit: int = Query(default=20, ge=1, le=100)) -> dict:
    """PACS 스터디 목록 (비PHI 메타만 — 환자명 제외). 감사."""
    audit.info("PHI_ACCESS resource=PACS/studies endpoint=imaging-list")
    o = OrthancClient()
    try:
        studies = o.search_studies(limit=limit, includefield="00080060,00080061,00080020,00081030,00201208")
    except Exception as e:  # noqa: BLE001
        raise ext_error("PACS_ERROR", e)
    out = []
    for s in studies if isinstance(studies, list) else []:
        mod = _v(s, "00080061") or _v(s, "00080060") or "?"
        out.append({
            "studyUID": _v(s, "0020000D"),
            "modality": mod, "date": _v(s, "00080020"),
            "description": _v(s, "00081030"), "instances": _v(s, "00201208"),
        })
    return {"data": out, "meta": {"count": len(out), "source": "PACS DICOMweb", "stored": False}}


class AnalyzeReq(BaseModel):
    study_uid: str
    modality: str | None = None
    body_part: str = ""
    clinical_info: str = ""


@router.post("/analyze")
def analyze(req: AnalyzeReq) -> dict:
    """스터디 첫 영상 → MedGemma AI 판독(소견/판독/권고). 온디맨드·미저장·감사."""
    _guard_clinical_info(req.clinical_info)   # PHI 가드 — clinical_info가 AI 서버로 나감
    audit.info("PHI_ACCESS resource=PACS/study/%s endpoint=imaging-analyze", req.study_uid)
    o = OrthancClient()
    img = o.first_rendered(req.study_uid)
    if not img:
        raise HTTPException(status_code=404, detail={"error": {"code": "NO_IMAGE", "message": "렌더 영상 없음"}})
    bytes_, _ct = img
    modality = (req.modality or _MOD.get((req.modality or "").upper(), "xray")) or "xray"
    modality = _MOD.get(modality.upper(), modality.lower())
    try:
        r = AIClient().vision_analyze(bytes_, modality=modality, body_part=req.body_part, clinical_info=req.clinical_info)
    except Exception as e:  # noqa: BLE001
        raise ext_error("AI_VISION_ERROR", e)
    return {"data": {
        "studyUID": req.study_uid, "modality": modality,
        "findings": r.get("findings"), "impression": r.get("impression"),
        "recommendations": r.get("recommendations"), "model": r.get("model"),
        "disclaimer": r.get("disclaimer", "AI 참고용 분석입니다."),
    }, "meta": {"source": "PACS+MedGemma (on-demand)", "stored": False}}


@router.post("/precheck")
def precheck(req: AnalyzeReq) -> dict:
    """E5 영상 사전검증 — 품질(노출·해상도·블러)+분류(모달리티·부위·의료영상 여부). 온디맨드·미저장·감사.
    판독 전 품질 게이트(저품질·비의료영상 조기 경고)."""
    audit.info("PHI_ACCESS resource=PACS/study/%s endpoint=imaging-precheck", req.study_uid)
    img = OrthancClient().first_rendered(req.study_uid)
    if not img:
        raise HTTPException(status_code=404, detail={"error": {"code": "NO_IMAGE", "message": "렌더 영상 없음"}})
    try:
        r = AIClient().vision_precheck(img[0], modality=(req.modality or ""))
    except Exception as e:  # noqa: BLE001
        raise ext_error("AI_VISION_ERROR", e)
    cls = r.get("classification") or {}
    q = r.get("quality") or {}
    is_medical = r.get("is_medical")
    if is_medical is None:
        is_medical = cls.get("is_medical")  # AI는 classification.is_medical에 둠
    return {"data": {"studyUID": req.study_uid, "isMedical": is_medical,
                     "classification": cls, "quality": q, "confidence": r.get("confidence"),
                     "model": r.get("model"), "issues": q.get("issues") or []},
            "meta": {"source": "PACS+MedGemma precheck (on-demand)", "stored": False}}


@router.post("/dual-read")
def dual_read(req: AnalyzeReq) -> dict:
    """E5 이중판독 — MedGemma 1차+2차 모델 독립 판독 + 비교(단일 모델 누락 보완). 온디맨드·미저장·감사."""
    _guard_clinical_info(req.clinical_info)   # PHI 가드 — clinical_info가 AI 서버로 나감
    audit.info("PHI_ACCESS resource=PACS/study/%s endpoint=imaging-dual-read", req.study_uid)
    img = OrthancClient().first_rendered(req.study_uid)
    if not img:
        raise HTTPException(status_code=404, detail={"error": {"code": "NO_IMAGE", "message": "렌더 영상 없음"}})
    modality = _MOD.get((req.modality or "").upper(), (req.modality or "xray").lower())
    try:
        r = AIClient().vision_dual_read(img[0], modality=modality, body_part=req.body_part,
                                        clinical_info=req.clinical_info)
    except Exception as e:  # noqa: BLE001
        raise ext_error("AI_VISION_ERROR", e)
    comp = r.get("comparison") or {}
    return {"data": {"studyUID": req.study_uid, "modality": modality,
                     "primary": r.get("primary_read") or {}, "secondary": r.get("secondary_read") or {},
                     "comparison": comp,
                     "disclaimer": comp.get("disclaimer", "AI 이중판독 보조 · 영상의학과 전문의 최종 판독")},
            "meta": {"source": "PACS+MedGemma dual-read (on-demand)", "stored": False}}


class StructReq(BaseModel):
    study_uid: str
    modality: str | None = None
    body_part: str = ""


@router.post("/structured")
def structured(req: StructReq) -> dict:
    """E5 구조화 판독(BI-RADS/Lung-RADS 등). 온디맨드·미저장·감사."""
    audit.info("PHI_ACCESS resource=PACS/study/%s endpoint=imaging-structured", req.study_uid)
    img = OrthancClient().first_rendered(req.study_uid)
    if not img:
        raise HTTPException(status_code=404, detail={"error": {"code": "NO_IMAGE", "message": "렌더 영상 없음"}})
    modality = _MOD.get((req.modality or "").upper(), (req.modality or "xray").lower())
    try:
        r = AIClient().vision_structured(img[0], modality=modality, body_part=req.body_part)
    except Exception as e:  # noqa: BLE001
        raise ext_error("AI_VISION_ERROR", e)
    return {"data": {"studyUID": req.study_uid, "modality": modality, "report": r.get("report"),
                     "model": r.get("model"), "disclaimer": r.get("disclaimer", "AI 참고용 분석입니다.")},
            "meta": {"source": "PACS+MedGemma structured (on-demand)", "stored": False}}


class CompareReq(BaseModel):
    current_study: str
    prior_study: str
    modality: str | None = None
    body_part: str = ""


@router.post("/compare")
def compare(req: CompareReq) -> dict:
    """E5 비교 판독(현재 vs 이전). 온디맨드·미저장·감사."""
    audit.info("PHI_ACCESS resource=PACS/compare/%s,%s endpoint=imaging-compare", req.current_study, req.prior_study)
    o = OrthancClient()
    cur, pri = o.first_rendered(req.current_study), o.first_rendered(req.prior_study)
    if not cur or not pri:
        raise HTTPException(status_code=404, detail={"error": {"code": "NO_IMAGE", "message": "렌더 영상 없음(현재/이전)"}})
    modality = _MOD.get((req.modality or "").upper(), (req.modality or "xray").lower())
    try:
        r = AIClient().vision_compare(cur[0], pri[0], modality=modality, body_part=req.body_part)
    except Exception as e:  # noqa: BLE001
        raise ext_error("AI_VISION_ERROR", e)
    rep = r.get("report")
    comparison = r.get("comparison") or (rep.get("comparison") if isinstance(rep, dict) else None)
    findings = r.get("findings") or (rep if isinstance(rep, str) else None)
    return {"data": {"current": req.current_study, "prior": req.prior_study, "modality": modality,
                     "findings": findings, "impression": r.get("impression"), "comparison": comparison,
                     "report": rep, "model": r.get("model"), "disclaimer": r.get("disclaimer", "AI 참고용 분석입니다.")},
            "meta": {"source": "PACS+MedGemma compare (on-demand)", "stored": False}}


# 영상 판독 한글화: AI 서버 v2.106.1부터 vision 경로(dual-read·analyze·report·describe)가
# language=ko 시 _ensure_korean으로 **네이티브 한글 반환**(트윈은 이미 language=ko 전송 → 자동 수혜).
# /translate는 이제 폴백/수동 재번역용(구버전 AI·영어 잔존 시). 자유 텍스트라 식별자 추정 숫자열 차단(H2 일관).
_PHI_ID_RE = re.compile(r"\d{6}\s*-\s*\d{7}|\d{7,}")


def _guard_clinical_info(text: str | None) -> None:
    """clinical_info 등 AI 서버로 나가는 자유 텍스트에 식별자 추정 숫자열이 있으면 차단.
    translate와 동일 정책(H2) — analyze/dual-read의 clinical_info에도 적용해 PHI가 vision 경로로
    새는 것을 방지. (숫자 식별자만 차단·이름/생년월일은 별도 정책 — `_PHI_ID_RE` 한계 인지)."""
    if text and _PHI_ID_RE.search(text):
        raise HTTPException(status_code=400, detail={"error": {"code": "PHI_SUSPECTED",
                            "message": "임상정보란에 식별자 추정 숫자열 — 환자 식별정보는 입력하지 마세요(비식별만)"}})


class TranslateReq(BaseModel):
    text: str


@router.post("/translate")
def translate(req: TranslateReq) -> dict:
    """영문 영상 판독 텍스트 → 한국어(qwen2.5). 온디맨드·미저장·감사.
    (식별자 추정 숫자열은 서버 차단 — 비식별 판독문만)."""
    text = (req.text or "").strip()
    if len(text) < 2:
        raise HTTPException(status_code=400, detail={"error": {"code": "BAD_QUERY", "message": "번역할 텍스트가 너무 짧습니다"}})
    if len(text) > 8000:
        raise HTTPException(status_code=413, detail={"error": {"code": "TEXT_TOO_LONG", "message": "텍스트가 너무 깁니다(최대 8000자)"}})
    if _PHI_ID_RE.search(text):
        raise HTTPException(status_code=400, detail={"error": {"code": "PHI_SUSPECTED",
                            "message": "식별자 추정 숫자열 — 판독문 외 환자 식별정보는 입력하지 마세요"}})
    audit.info("PHI_ACCESS resource=PACS/translate endpoint=imaging-translate len=%d", len(text))
    try:
        r = AIClient().clinical_translate(text)
    except Exception as e:  # noqa: BLE001
        raise ext_error("AI_TRANSLATE_ERROR", e)
    return {"data": {"translation": r.get("translation"), "model": r.get("model")},
            "meta": {"source": "WeRU.B clinical/translate (on-demand)", "stored": False}}


@router.get("/preview")
def preview(study_uid: str) -> Response:
    """스터디 첫 영상 미리보기(JPEG). PHI — 감사·미저장."""
    audit.info("PHI_ACCESS resource=PACS/study/%s endpoint=imaging-preview", study_uid)
    img = OrthancClient().first_rendered(study_uid)
    if not img:
        raise HTTPException(status_code=404, detail={"error": {"code": "NO_IMAGE", "message": "렌더 영상 없음"}})
    return Response(content=img[0], media_type=img[1])
