"""OrthancClient 단위 — multipart 파싱·QIDO/WADO(FakeClient 라우팅). 커버리지 하드닝."""
from twin.clients.orthanc import OrthancClient, _extract_dicom_part


# ── 순수함수: multipart/related DICOM 파트 추출 ──
def test_extract_dicom_part_direct_passthrough():
    body = b"DICM-rawbytes"
    assert _extract_dicom_part(body, "application/dicom") == body


def test_extract_dicom_part_multipart():
    payload = b"DICM" + b"x" * 300
    ct = 'multipart/related; type="application/dicom"; boundary=BND'
    body = b"--BND\r\nContent-Type: application/dicom\r\n\r\n" + payload + b"\r\n--BND--"
    out = _extract_dicom_part(body, ct)
    assert out.startswith(b"DICM") and len(out) >= 300


class _Resp:
    def __init__(self, *, j=None, content=b"", status=200, ctype="application/dicom+json"):
        self._j, self.content, self.status_code = j, content, status
        self.headers = {"content-type": ctype}

    def raise_for_status(self):
        pass

    def json(self):
        return self._j


class _Route:
    """URL 부분일치 라우팅(가장 구체적 순서 우선)."""
    def __init__(self, routes):
        self.routes = routes

    def get(self, url, params=None, headers=None):
        for sub, resp in self.routes:
            if sub in url:
                return resp
        return _Resp(j=[], status=404)


def _client(routes):
    c = OrthancClient()
    c._client = _Route(routes)
    return c


def test_search_studies_and_metadata():
    c = _client([("/studies", _Resp(j=[{"x": 1}]))])
    assert c.search_studies(limit=5) == [{"x": 1}]
    c2 = _client([("/metadata", _Resp(j={"m": 1}))])
    assert c2.study_metadata("1.2.3") == {"m": 1}


def test_ping():
    assert _client([("/studies", _Resp(j=[], status=200))]).ping() is True
    assert _client([("/studies", _Resp(j=[], status=500))]).ping() is False


def test_first_rendered_skips_nonimage_returns_jpeg():
    routes = [
        ("/rendered", _Resp(content=b"J" * 600, status=200, ctype="image/jpeg")),
        ("/series/S1/instances", _Resp(j=[{"00080018": {"Value": ["I1"]}}])),
        ("/series", _Resp(j=[
            {"00080060": {"Value": ["SR"]}, "0020000E": {"Value": ["S0"]}},   # 비영상 → skip
            {"00080060": {"Value": ["CT"]}, "0020000E": {"Value": ["S1"]}},
        ])),
    ]
    out = _client(routes).first_rendered("1.2.3")
    assert out is not None and out[1] == "image/jpeg" and len(out[0]) > 500


def test_download_ct_series_picks_largest():
    payload = b"DICM" + b"y" * 300
    routes = [
        ("/instances/I", _Resp(content=payload, status=200, ctype="application/dicom")),
        ("/series/SBIG/instances", _Resp(j=[{"00080018": {"Value": ["I1"]}},
                                            {"00080018": {"Value": ["I2"]}}])),
        ("/series/SSMALL/instances", _Resp(j=[{"00080018": {"Value": ["I9"]}}])),
        ("/series", _Resp(j=[
            {"00080060": {"Value": ["CT"]}, "0020000E": {"Value": ["SSMALL"]}},
            {"00080060": {"Value": ["CT"]}, "0020000E": {"Value": ["SBIG"]}},
        ])),
    ]
    out = _client(routes).download_ct_series("1.2.3")
    assert len(out) == 2 and all(b.startswith(b"DICM") for b in out)   # 큰 시리즈(2인스턴스) 선택


def test_download_ct_series_no_series_empty():
    assert _client([("/series", _Resp(j=[]))]).download_ct_series("1.2.3") == []
