"""R2 영상 메시 스테이징 — Orthanc CT 시리즈 → 비식별 NIfTI.gz → HMAC 서명 토큰(TTL).

설계(ai-server-avatar-r1r2-handoff §R2): 트윈이 픽셀 소유. CT 시리즈를 NIfTI.gz로 변환,
짧은TTL 서명 URL 게시 → AI 백그라운드 다운로드(202+폴링)·TotalSegmentator→glTF.
★ 비식별: NIfTI는 DICOM 태그·PatientID 미포함(형상만). 서명 토큰=HMAC(study_uid prefix·exp).
   Redis에 바이트 임시저장(TTL)·1회성. studyUID 원문은 토큰에 미포함(해시 prefix만).
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import os
import tempfile
import time

from .config import settings

log = logging.getLogger("twin.imaging_stage")

_STAGE_DIR = os.path.join(tempfile.gettempdir(), "twin-mesh-stage")


def _stage_path(token_id: str) -> str:
    return os.path.join(_STAGE_DIR, f"{token_id}.nii.gz")


def _cleanup_expired() -> None:
    """TTL 초과 스테이징 파일 정리(스테이징마다 호출 — 디스크 누적 방지)."""
    try:
        os.makedirs(_STAGE_DIR, exist_ok=True)
        cutoff = time.time() - settings.mesh_stage_ttl_sec
        for fn in os.listdir(_STAGE_DIR):
            p = os.path.join(_STAGE_DIR, fn)
            if os.path.isfile(p) and os.path.getmtime(p) < cutoff:
                os.remove(p)
    except Exception:  # noqa: BLE001
        log.debug("스테이징 만료 정리 실패(무해·다음 주기 재시도)", exc_info=True)


def _secret() -> bytes:
    # 하드코딩 폴백 제거(보안): 두 시크릿 미설정 시 공개 리포의 상수가 서명키가 되어 토큰 위조 가능했음.
    # 이제 시크릿 부재 → 예외(fail-closed). staged 서명/검증 불가로 기능 비활성(프로덕션은 시크릿 존재).
    s = settings.twin_launch_secret or settings.twin_api_key
    if not s:
        raise RuntimeError("mesh 스테이징 서명 시크릿 미설정 — TWIN_LAUNCH_SECRET 또는 TWIN_API_KEY 필요")
    return s.encode()


def _sign(token_id: str, exp: int) -> str:
    msg = f"{token_id}.{exp}".encode()
    sig = hmac.new(_secret(), msg, hashlib.sha256).hexdigest()[:32]
    return f"{token_id}.{exp}.{sig}"


def verify_token(token: str) -> str | None:
    """서명 토큰 검증 → token_id(Redis 키). 실패/만료 시 None."""
    try:
        token_id, exp_s, sig = token.rsplit(".", 2)
        exp = int(exp_s)
    except (ValueError, AttributeError):
        return None
    if time.time() > exp:
        return None
    expected = hmac.new(_secret(), f"{token_id}.{exp}".encode(), hashlib.sha256).hexdigest()[:32]
    if not hmac.compare_digest(expected, sig):
        return None
    return token_id


def _list_nii(out_dir: str) -> list[str]:
    return [f for f in os.listdir(out_dir) if f.endswith(".nii.gz")]


# 복셀 예산: 프리얼로케이트 볼륨 상한(int16). 45M≈90MB → 512MB 컨테이너(api 베이스라인+임포트) 안전.
_VOXEL_BUDGET = 45_000_000


def _lean_convert(in_dir: str, out_dir: str, voxel_budget: int = _VOXEL_BUDGET) -> None:
    """메모리 바운드 수동 변환(512MB 컨테이너 안전). 슬라이스별 디스크 스트리밍 → 프리얼로케이트
    int16 볼륨 → LPS→RAS 어파인 + RescaleSlope/Intercept 보존(HU). voxel_budget 초과 시 슬라이스
    서브샘플(fast 메시엔 충분).

    ★ dicom2nifti(전체 슬라이스 동시 로드)는 512MB cgroup에서 OOM → **cgroup OOM 킬러가 api
      uvicorn까지 동반 살해**할 위험이 있어 미사용. 본 경로는 한 번에 슬라이스 1장만 메모리 보유.
    """
    import glob

    import nibabel as nib
    import numpy as np
    import pydicom

    files = glob.glob(os.path.join(in_dir, "*.dcm"))
    if not files:
        return
    metas: list[tuple[float, str]] = []
    geom: dict | None = None
    for f in files:
        ds = pydicom.dcmread(f, stop_before_pixels=True, force=True)
        try:
            z = float(ds.ImagePositionPatient[2])
        except Exception:  # noqa: BLE001
            z = float(getattr(ds, "InstanceNumber", len(metas)))
        metas.append((z, f))
        if geom is None and "Rows" in ds:
            geom = {
                "rows": int(ds.Rows), "cols": int(ds.Columns),
                "ps": [float(x) for x in getattr(ds, "PixelSpacing", [1.0, 1.0])],
                "iop": [float(x) for x in getattr(ds, "ImageOrientationPatient", [1, 0, 0, 0, 1, 0])],
                "slope": float(getattr(ds, "RescaleSlope", 1) or 1),
                "inter": float(getattr(ds, "RescaleIntercept", 0) or 0),
                "pr": int(getattr(ds, "PixelRepresentation", 1) or 0),
                "ts": str(ds.file_meta.TransferSyntaxUID) if ds.file_meta else "",
            }
    if geom is None:
        return
    metas.sort(key=lambda x: x[0])
    rows, cols = geom["rows"], geom["cols"]
    stride = 1  # 복셀 예산 → 슬라이스 stride(메모리 상한 보장)
    while rows * cols * ((len(metas) + stride - 1) // stride) > voxel_budget:
        stride += 1
    sel = metas[::stride]
    n = len(sel)
    if n < 2:
        return
    # 비압축 전송구문만 frombuffer(린). 압축이면 슬라이스별 pixel_array(디코드, 여전히 1장씩).
    uncompressed = geom["ts"] in (
        "1.2.840.10008.1.2", "1.2.840.10008.1.2.1", "1.2.840.10008.1.2.2")
    raw_dtype = np.dtype("<i2") if geom["pr"] == 1 else np.dtype("<u2")
    vol = np.empty((cols, rows, n), dtype=np.int16)  # (i,j,k)
    ipp0 = ippN = None
    for k, (z, f) in enumerate(sel):
        ds = pydicom.dcmread(f, force=True)
        if uncompressed:
            a = np.frombuffer(ds.PixelData, dtype=raw_dtype)
            a = a[:rows * cols] if a.size >= rows * cols else np.pad(a, (0, rows * cols - a.size))
            sl = a.reshape(rows, cols).astype(np.int16)
        else:
            sl = ds.pixel_array.astype(np.int16)
        vol[:, :, k] = sl.T  # [row,col] → [col=i, row=j]
        if k == 0:
            ipp0 = [float(x) for x in getattr(ds, "ImagePositionPatient", [0, 0, 0])]
        if k == n - 1:
            ippN = [float(x) for x in getattr(ds, "ImagePositionPatient", [0, 0, float(n)])]
        del ds, sl
    iop, ps = geom["iop"], geom["ps"]
    rdir, cdir = np.array(iop[0:3]), np.array(iop[3:6])
    sdir = (np.array(ippN) - np.array(ipp0)) / max(n - 1, 1)
    aff = np.eye(4)
    aff[:3, 0] = rdir * ps[1]   # i=열 방향 · 열간격
    aff[:3, 1] = cdir * ps[0]   # j=행 방향 · 행간격
    aff[:3, 2] = sdir           # k=슬라이스 방향(두께·stride 반영)
    aff[:3, 3] = ipp0
    aff[0, :] *= -1             # DICOM LPS → NIfTI RAS
    aff[1, :] *= -1
    img = nib.Nifti1Image(vol, aff)
    img.header.set_slope_inter(geom["slope"], geom["inter"])
    nib.save(img, os.path.join(out_dir, "volume.nii.gz"))


def _convert_worker(in_dir: str, out_dir: str) -> None:
    """자식 프로세스: 메모리 바운드 lean 변환(크래시·메모리 격리)."""
    _lean_convert(in_dir, out_dir)


def _dicom_to_nifti_gz(dicom_bytes: list[bytes], timeout_sec: float = 120.0) -> bytes | None:
    """raw DICOM → NIfTI.gz(메모리 바운드 lean 변환). **별도 프로세스+타임아웃 격리** — 변환
    크래시/행/메모리 스파이크가 api 워커를 죽이지 않음. 실패/타임아웃/빈결과 시 None.
    ★ 부모(api) raw 바이트는 디스크 기록 후 즉시 해제 — 변환 중 미보유(512MB 안전)."""
    if not dicom_bytes:
        return None
    import multiprocessing as mp
    with tempfile.TemporaryDirectory() as d:
        for i, b in enumerate(dicom_bytes):
            with open(os.path.join(d, f"i{i:04d}.dcm"), "wb") as f:
                f.write(b)
        dicom_bytes.clear()  # 부모 메모리 해제(디스크에 보존됨) — 변환과 raw 보유 미중첩
        out_dir = os.path.join(d, "nii")
        os.makedirs(out_dir, exist_ok=True)
        try:
            ctx = mp.get_context("spawn")  # fork 회피(서버 스레드 안전)
            p = ctx.Process(target=_convert_worker, args=(d, out_dir))
            p.start()
            p.join(timeout_sec)
            if p.is_alive():
                p.terminate()
                p.join(5)
                log.warning("NIfTI 변환 타임아웃 — 중단(%ss)", timeout_sec)
                return None
            if p.exitcode != 0:
                log.warning("NIfTI 변환 비정상 종료(exit=%s) — 메모리/크래시 격리됨", p.exitcode)
                return None
        except Exception:  # noqa: BLE001
            log.warning("NIfTI 변환 실행 실패", exc_info=True)
            return None
        niis = _list_nii(out_dir)
        if not niis:
            return None
        with open(os.path.join(out_dir, niis[0]), "rb") as f:
            return f.read()  # 이미 gz


def stage_ct(study_uid: str) -> dict:
    """CT 스터디 → NIfTI.gz 스테이징 → {token, url, expiresInSec, bytes} 또는 {error}."""
    from .clients.orthanc import OrthancClient
    oc = OrthancClient()
    sanity = oc.volume_sanity(study_uid)   # #2: studyUID↔Orthanc 정합 조기 점검(명확 실패)
    if not sanity["ok"]:
        return {"error": sanity["reason"] or "CT/MR 볼륨 없음", "sanity": sanity}
    dcm = oc.download_ct_series(study_uid)
    if not dcm:
        return {"error": "CT 시리즈 없음/다운로드 실패"}
    n_inst = len(dcm)  # 변환이 dcm 리스트를 비우므로 사전 캡처
    nii = _dicom_to_nifti_gz(dcm)
    if not nii:
        # 변환 실패 시 gzip 원본 폴백 금지 — 명시 실패(형식 보장)
        return {"error": "NIfTI 변환 실패(비CT/단일슬라이스 가능)"}
    _cleanup_expired()
    token_id = hashlib.sha256(f"{study_uid}:{len(nii)}:{time.time()}".encode()).hexdigest()[:24]
    exp = int(time.time()) + settings.mesh_stage_ttl_sec
    with open(_stage_path(token_id), "wb") as f:
        f.write(nii)
    token = _sign(token_id, exp)
    base = settings.mesh_stage_public_base.rstrip("/")
    url = f"{base}/api/v1/imaging/staged/{token}" if base else f"/api/v1/imaging/staged/{token}"
    return {"token": token, "url": url, "expiresInSec": settings.mesh_stage_ttl_sec,
            "bytes": len(nii), "format": "nifti_gz", "instances": n_inst, "deidentified": True}


def retrieve(token: str) -> bytes | None:
    """서명 토큰 → 스테이징 NIfTI.gz 바이트. 검증 실패/만료/부재 시 None."""
    token_id = verify_token(token)
    if not token_id:
        return None
    p = _stage_path(token_id)
    if not os.path.isfile(p):
        return None
    with open(p, "rb") as f:
        return f.read()
