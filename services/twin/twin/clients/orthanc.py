"""Orthanc DICOMweb 클라이언트 (PACS).

QIDO-RS(검색)/WADO-RS(조회). 인증: Basic.
영상 트윈(P3/P4) 및 영상 AI 입력 경로.
"""
from __future__ import annotations

from typing import Any

import httpx

from . import safe_seg
from ..config import settings


def _extract_dicom_part(body: bytes, content_type: str) -> bytes:
    """multipart/related 응답에서 DICOM 파트 바이트 추출(boundary 분리). 단일 part 가정."""
    if "multipart" not in content_type.lower():
        return body  # 직접 application/dicom
    import re
    m = re.search(r'boundary="?([^";]+)"?', content_type)
    if not m:
        return body
    boundary = ("--" + m.group(1)).encode()
    parts = body.split(boundary)
    for p in parts:
        i = p.find(b"\r\n\r\n")
        if i != -1 and b"DICM" in p[:200] or (i != -1 and len(p) > 200):
            payload = p[i + 4:]
            return payload.rstrip(b"\r\n-")
    return body


class OrthancClient:
    def __init__(self) -> None:
        self._base = settings.orthanc_dicomweb_url.rstrip("/")
        auth = None
        if settings.orthanc_username:
            auth = (settings.orthanc_username, settings.orthanc_password)
        self._client = httpx.Client(base_url=self._base, auth=auth, timeout=15.0, follow_redirects=True)

    def search_studies(self, limit: int = 20, **filters: Any) -> list[dict]:
        """QIDO-RS: 스터디 검색 (DICOM JSON)."""
        params: dict[str, Any] = {"limit": limit, **filters}
        r = self._client.get("/studies", params=params, headers={"Accept": "application/dicom+json"})
        r.raise_for_status()
        return r.json()

    def study_metadata(self, study_uid: str) -> Any:
        study_uid = safe_seg(study_uid)
        r = self._client.get(f"/studies/{study_uid}/metadata", headers={"Accept": "application/dicom+json"})
        r.raise_for_status()
        return r.json()

    def _json(self, path: str) -> list:
        r = self._client.get(path, headers={"Accept": "application/dicom+json"})
        r.raise_for_status()
        return r.json() if r.status_code == 200 else []

    # 렌더 불가(비영상) 모달리티 — 건너뜀
    _NON_IMAGE_MOD = {"RTPLAN", "RTSTRUCT", "RTDOSE", "RTRECORD", "SR", "PR", "KO", "SEG", "REG"}

    def first_rendered(self, study_uid: str, max_tries: int = 12) -> tuple[bytes, str] | None:
        """렌더 가능한 첫 영상 인스턴스(JPEG) 반환. 시리즈·인스턴스 순회, 비영상 SOP 건너뜀."""
        study_uid = safe_seg(study_uid)
        tries = 0
        for s in self._json(f"/studies/{study_uid}/series"):
            mod = (s.get("00080060", {}).get("Value", [""]) or [""])[0]
            if str(mod).upper() in self._NON_IMAGE_MOD:
                continue
            seruid = s.get("0020000E", {}).get("Value", [None])[0]
            if not seruid:
                continue
            for inst in self._json(f"/studies/{study_uid}/series/{seruid}/instances"):
                iuid = inst.get("00080018", {}).get("Value", [None])[0]
                if not iuid:
                    continue
                tries += 1
                if tries > max_tries:
                    return None
                try:
                    r = self._client.get(
                        f"/studies/{study_uid}/series/{seruid}/instances/{iuid}/rendered",
                        headers={"Accept": "image/jpeg"})
                    ct = r.headers.get("content-type", "")
                    if r.status_code == 200 and len(r.content) > 500 and ct.startswith("image"):
                        return r.content, "image/jpeg"
                except Exception:  # noqa: BLE001
                    continue
        return None

    # 3D 볼륨 변환 대상 모달리티(CT/MR) — US·CR·DX 등 단면/2D는 메시 변환 부적합(#2 정합).
    _VOLUME_MOD = {"CT", "MR", "MRI", "PT"}

    def volume_sanity(self, study_uid: str, min_slices: int = 2) -> dict:
        """#2: studyUID↔Orthanc 콘텐츠 정합 점검 — CT/MR 볼륨 존재·슬라이스 충분 여부.
        반환: {ok, modality, instanceCount, seriesModalities, reason}. P2026-0008류(UID↔실콘텐츠 불일치) 조기 검출."""
        study_uid = safe_seg(study_uid)
        found: list[dict] = []
        best_mod, best_n = None, 0
        for s in self._json(f"/studies/{study_uid}/series"):
            mod = str((s.get("00080060", {}).get("Value", [""]) or [""])[0]).upper()
            seruid = s.get("0020000E", {}).get("Value", [None])[0]
            if not seruid:
                continue
            n = len(self._json(f"/studies/{study_uid}/series/{seruid}/instances"))
            found.append({"modality": mod, "instances": n})
            if mod in self._VOLUME_MOD and n > best_n:
                best_mod, best_n = mod, n
        ok = best_mod is not None and best_n >= min_slices
        reason = None
        if best_mod is None:
            present = ", ".join(sorted({f"{m['modality']}×{m['instances']}" for m in found})) or "(시리즈 없음)"
            reason = f"CT/MR 볼륨 시리즈 없음 (Orthanc 실콘텐츠: {present}) — HIS DicomStudy↔Orthanc UID 정합 확인 필요"
        elif best_n < min_slices:
            reason = f"{best_mod} 시리즈 {best_n}장 — 볼륨 부족(단일 인스턴스 의심), UID↔실콘텐츠 정합 확인 필요"
        return {"ok": ok, "modality": best_mod, "instanceCount": best_n,
                "seriesModalities": found, "reason": reason}

    def download_ct_series(self, study_uid: str, max_instances: int = 600) -> list[bytes]:
        """R2: 스터디에서 가장 큰 CT/MR 시리즈의 raw DICOM 인스턴스 바이트 다운로드(NIfTI 변환용).
        WADO-RS multipart/dicom. **볼륨 모달리티(CT/MR)만** 대상(#2: US/CR 단면 오선택 방지), 인스턴스 최다 시리즈 선택."""
        study_uid = safe_seg(study_uid)
        best_ser, best_n = None, -1
        for s in self._json(f"/studies/{study_uid}/series"):
            mod = str((s.get("00080060", {}).get("Value", [""]) or [""])[0]).upper()
            if mod not in self._VOLUME_MOD:   # #2: 비볼륨(US/CR/DX/SR…) 제외
                continue
            seruid = s.get("0020000E", {}).get("Value", [None])[0]
            if not seruid:
                continue
            n = len(self._json(f"/studies/{study_uid}/series/{seruid}/instances"))
            if n > best_n:
                best_ser, best_n = seruid, n
        if not best_ser:
            return []
        out: list[bytes] = []
        for inst in self._json(f"/studies/{study_uid}/series/{best_ser}/instances")[:max_instances]:
            iuid = inst.get("00080018", {}).get("Value", [None])[0]
            if not iuid:
                continue
            try:  # WADO-RS 단일 인스턴스 raw DICOM
                r = self._client.get(f"/studies/{study_uid}/series/{best_ser}/instances/{iuid}",
                                     headers={"Accept": 'multipart/related; type="application/dicom"'})
                if r.status_code == 200 and r.content:
                    out.append(_extract_dicom_part(r.content, r.headers.get("content-type", "")))
            except Exception:  # noqa: BLE001
                continue
        return [b for b in out if b]

    def ping(self) -> bool:
        try:
            r = self._client.get("/studies", params={"limit": 1}, headers={"Accept": "application/dicom+json"})
            return r.status_code < 400
        except Exception:  # noqa: BLE001
            return False
