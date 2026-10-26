"""R2 영상 메시 스테이징 — HMAC 토큰 sign/verify·TTL·retrieve·엔드포인트 인증·lean 변환."""
import os
import time

import pytest


def test_token_sign_verify():
    from twin import imaging_stage as st
    exp = int(time.time()) + 600
    tok = st._sign("abc123", exp)
    assert st.verify_token(tok) == "abc123"
    # 변조 거부 — 서명 말미 2자를 **반드시 다른 값**으로 치환.
    # (구버전은 무조건 "00"으로 치환해, 서명이 우연히 "00"으로 끝나는 ~0.4% 실행에서
    #  변조본이 원본과 동일해져 스퓨리어스 실패했다.)
    tampered = tok[:-2] + ("01" if tok[-2:] != "01" else "02")
    assert tampered != tok
    assert st.verify_token(tampered) is None
    # 만료 거부
    assert st.verify_token(st._sign("x", int(time.time()) - 10)) is None
    assert st.verify_token("garbage") is None


def test_stage_and_retrieve(monkeypatch):
    """CT→NIfTI 변환 mock → 스테이징 파일 저장·서명URL·retrieve."""
    from twin import imaging_stage as st
    monkeypatch.setattr(st, "_dicom_to_nifti_gz", lambda dcm: b"\x1f\x8b NIIGZ-FAKE")  # gz 매직+더미
    import twin.clients.orthanc as orth

    class _Orth:
        def volume_sanity(self, uid, min_slices=2):
            return {"ok": True, "modality": "CT", "instanceCount": 2, "seriesModalities": [], "reason": None}

        def download_ct_series(self, uid, max_instances=600):
            return [b"DCM1", b"DCM2"]
    monkeypatch.setattr(st, "OrthancClient", _Orth, raising=False)
    monkeypatch.setattr(orth, "OrthancClient", _Orth)
    res = st.stage_ct("1.2.3.4.243220")
    assert res.get("token") and res["format"] == "nifti_gz" and res["deidentified"] is True
    assert res["bytes"] == len(b"\x1f\x8b NIIGZ-FAKE")
    # retrieve 왕복
    assert st.retrieve(res["token"]) == b"\x1f\x8b NIIGZ-FAKE"
    assert st.retrieve("bad.0.token") is None


def test_stage_no_ct(monkeypatch):
    from twin import imaging_stage as st

    class _Orth:
        def volume_sanity(self, uid, min_slices=2):
            return {"ok": False, "modality": None, "instanceCount": 0,
                    "seriesModalities": [], "reason": "CT/MR 볼륨 시리즈 없음 — 정합 확인 필요"}

        def download_ct_series(self, uid, max_instances=600):
            return []
    monkeypatch.setattr(st, "OrthancClient", _Orth, raising=False)
    import twin.clients.orthanc as orth
    monkeypatch.setattr(orth, "OrthancClient", _Orth)
    assert st.stage_ct("nope").get("error")


def test_staged_endpoint_token_only(client, monkeypatch):
    """GET /staged/{token}은 API키 없이 서명 토큰으로 접근(AI 페치). 무효 토큰 404."""
    from twin import imaging_stage as st
    exp = int(time.time()) + 600
    tok = st._sign("tk1", exp)
    import os
    os.makedirs(st._STAGE_DIR, exist_ok=True)
    with open(st._stage_path("tk1"), "wb") as f:
        f.write(b"\x1f\x8bVOL")
    # API 키 헤더 없이 (서명 토큰만)
    r = client.get(f"/api/v1/imaging/staged/{tok}")
    assert r.status_code == 200 and r.content == b"\x1f\x8bVOL"
    assert r.headers["content-type"] == "application/gzip"
    # 무효 토큰
    assert client.get("/api/v1/imaging/staged/bad.0.x").status_code == 404


def test_stage_mesh_requires_auth(client):
    """POST stage-mesh는 인증 필요(의료진 액션)."""
    r = client.post("/api/v1/imaging/1.2.3/stage-mesh")  # API키 없음
    assert r.status_code == 401


def _synth_ct_slices(tmp, n=8, rows=16, cols=16, thick=2.5):
    """합성 비압축 CT 시리즈(Explicit VR LE, int16) 생성 — lean 변환 검증용."""
    import numpy as np
    from pydicom.dataset import FileDataset, FileMetaDataset
    from pydicom.uid import ExplicitVRLittleEndian, generate_uid
    paths = []
    for k in range(n):
        meta = FileMetaDataset()
        meta.MediaStorageSOPClassUID = "1.2.840.10008.5.1.4.1.1.2"  # CT Image
        meta.MediaStorageSOPInstanceUID = generate_uid()
        meta.TransferSyntaxUID = ExplicitVRLittleEndian
        ds = FileDataset(None, {}, file_meta=meta, preamble=b"\0" * 128)
        ds.Modality = "CT"
        ds.Rows, ds.Columns = rows, cols
        ds.PixelSpacing = [0.7, 0.7]
        ds.SliceThickness = thick
        ds.ImageOrientationPatient = [1, 0, 0, 0, 1, 0]
        ds.ImagePositionPatient = [-10.0, -10.0, -100.0 + k * thick]
        ds.InstanceNumber = k + 1
        ds.BitsAllocated = 16
        ds.BitsStored = 16
        ds.HighBit = 15
        ds.PixelRepresentation = 1  # signed
        ds.SamplesPerPixel = 1
        ds.PhotometricInterpretation = "MONOCHROME2"
        ds.RescaleSlope = 1
        ds.RescaleIntercept = -1024
        arr = np.full((rows, cols), k * 100 - 1000, dtype=np.int16)  # 슬라이스별 식별값
        ds.PixelData = arr.tobytes()
        p = os.path.join(tmp, f"s{k:03d}.dcm")
        ds.save_as(p, enforce_file_format=True)  # pydicom 3.x: 정식 DICOM 파일(preamble+meta)
        paths.append(p)
    return paths


def test_lean_convert_volume(tmp_path):
    """lean 변환: 비압축 CT 시리즈 → 슬라이스 순서·기하(voxel 크기)·HU(slope/inter) 보존 NIfTI.gz."""
    pytest.importorskip("nibabel")
    pytest.importorskip("pydicom")
    import nibabel as nib
    import numpy as np

    from twin import imaging_stage as st
    in_dir = tmp_path / "dcm"
    out_dir = tmp_path / "nii"
    in_dir.mkdir()
    out_dir.mkdir()
    _synth_ct_slices(str(in_dir), n=8, rows=16, cols=16, thick=2.5)
    st._lean_convert(str(in_dir), str(out_dir))
    niis = st._list_nii(str(out_dir))
    assert niis, "NIfTI.gz 생성 실패"
    img = nib.load(os.path.join(str(out_dir), niis[0]))
    assert img.shape == (16, 16, 8)
    zooms = [round(float(z), 3) for z in img.header.get_zooms()[:3]]
    assert zooms == [0.7, 0.7, 2.5]  # voxel 크기 보존
    data = img.get_fdata()  # slope/inter 적용 HU
    # 슬라이스 k의 stored=k*100-1000, +intercept(-1024) → HU=k*100-2024
    assert int(round(data[0, 0, 0])) == -2024
    assert int(round(data[0, 0, 7])) == 700 - 2024 + 0  # k=7 → 700-2024
    assert np.all(np.isfinite(data))


def test_lean_convert_voxel_budget_subsamples(tmp_path):
    """voxel_budget 초과 시 슬라이스 서브샘플(stride)로 메모리 상한 보장."""
    pytest.importorskip("nibabel")
    pytest.importorskip("pydicom")
    import nibabel as nib

    from twin import imaging_stage as st
    in_dir = tmp_path / "dcm"
    out_dir = tmp_path / "nii"
    in_dir.mkdir()
    out_dir.mkdir()
    _synth_ct_slices(str(in_dir), n=10, rows=16, cols=16, thick=2.5)
    # 예산을 작게 → 절반 이하로 서브샘플
    st._lean_convert(str(in_dir), str(out_dir), voxel_budget=16 * 16 * 5)
    img = nib.load(os.path.join(str(out_dir), st._list_nii(str(out_dir))[0]))
    assert img.shape[2] <= 5  # stride 적용


def test_secret_no_hardcoded_fallback(monkeypatch):
    """결함 수정 — 시크릿 미설정 시 하드코딩 상수 폴백 금지(공개 리포 상수로 토큰 위조 방지)."""
    import pytest
    from twin import imaging_stage as st
    from twin.config import settings
    monkeypatch.setattr(settings, "twin_launch_secret", "")
    monkeypatch.setattr(settings, "twin_api_key", "")
    with pytest.raises(RuntimeError):
        st._secret()
    # 시크릿 있으면 정상
    monkeypatch.setattr(settings, "twin_launch_secret", "s")
    assert st._secret() == b"s"
