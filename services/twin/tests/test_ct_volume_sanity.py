"""#2 CT studyUID↔Orthanc 콘텐츠 정합 sanity check.

P2026-0008류 버그(HIS DicomStudy는 CT라는데 Orthanc 실콘텐츠는 US 1장) 조기 검출.
"""
from twin.clients.orthanc import OrthancClient


def _fake_json(series):
    """series=[(modality, seruid, instance_count), ...] → Orthanc DICOMweb _json 모킹."""
    def _json(path):
        if path.endswith("/series"):
            return [{"00080060": {"Value": [mod]}, "0020000E": {"Value": [suid]}}
                    for mod, suid, _ in series]
        for mod, suid, n in series:
            if path.endswith(f"/series/{suid}/instances"):
                return [{"00080018": {"Value": [f"inst{i}"]}} for i in range(n)]
        return []
    return _json


def _oc(monkeypatch, series):
    oc = OrthancClient()
    monkeypatch.setattr(oc, "_json", _fake_json(series))
    return oc


def test_us_only_is_mismatch(monkeypatch):
    # P2026-0008: studyUID가 US 1장으로 해석 → CT/MR 볼륨 없음
    r = _oc(monkeypatch, [("US", "s1", 1)]).volume_sanity("study")
    assert r["ok"] is False
    assert r["modality"] is None
    assert "US" in r["reason"] and "정합" in r["reason"]


def test_valid_ct_volume(monkeypatch):
    r = _oc(monkeypatch, [("CT", "s1", 133)]).volume_sanity("study")
    assert r["ok"] is True
    assert r["modality"] == "CT" and r["instanceCount"] == 133
    assert r["reason"] is None


def test_single_slice_ct_insufficient(monkeypatch):
    r = _oc(monkeypatch, [("CT", "s1", 1)]).volume_sanity("study")
    assert r["ok"] is False
    assert r["modality"] == "CT" and "볼륨 부족" in r["reason"]


def test_mixed_picks_ct_over_sr(monkeypatch):
    r = _oc(monkeypatch, [("SR", "s1", 1), ("CT", "s2", 80)]).volume_sanity("study")
    assert r["ok"] is True and r["modality"] == "CT" and r["instanceCount"] == 80


def test_download_skips_non_volume(monkeypatch):
    # US만 있으면 download_ct_series가 빈 리스트(US 오선택 방지) — WADO 호출 전 종료
    dcm = _oc(monkeypatch, [("US", "s1", 1)]).download_ct_series("study")
    assert dcm == []


def test_stage_ct_clear_error_on_mismatch(monkeypatch):
    # stage_ct가 sanity 불일치 시 명확 에러(다운로드/변환 시도 전)
    import twin.imaging_stage as st

    class _FakeOC:
        def volume_sanity(self, uid, min_slices=2):
            return {"ok": False, "modality": None, "instanceCount": 0,
                    "seriesModalities": [{"modality": "US", "instances": 1}],
                    "reason": "CT/MR 볼륨 시리즈 없음 (Orthanc 실콘텐츠: US×1) — 정합 확인 필요"}

    monkeypatch.setattr(st, "OrthancClient", lambda: _FakeOC(), raising=False)
    # stage_ct는 함수 내부에서 from .clients.orthanc import OrthancClient 하므로 그 경로를 패치
    import twin.clients.orthanc as orth
    monkeypatch.setattr(orth, "OrthancClient", lambda: _FakeOC())
    res = st.stage_ct("study")
    assert "error" in res and "정합" in res["error"]
    assert res.get("sanity", {}).get("modality") is None
