"""Hospital RUN (HIS) REST 클라이언트.

운영 트윈 데이터 소스: 병상/병동/입퇴원/운영통계.
인증: JWT (HIS_API_TOKEN 우선, 없으면 서비스계정 로그인).
HIS 응답 포맷: {data, meta} 또는 {error}.
"""
from __future__ import annotations

import logging
import time
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

import httpx

from . import safe_seg
from ..config import settings

log = logging.getLogger("twin.his")

# 프로세스 공유 토큰 캐시 (인스턴스마다 재로그인 방지) + TTL
_TOKEN_CACHE: dict[str, Any] = {"value": None, "exp": 0.0}
_TOKEN_TTL = 1500.0  # 25분 (만료 전 갱신; 401 시 강제 재인증)

# SMART Backend Services 읽기 토큰(system/*.read) 캐시 — 서비스 로그인과 별개.
_SMART_READ_CACHE: dict[str, Any] = {"value": None, "exp": 0.0}

# 레거시 서비스계정 Bearer의 /fhir/R4/* 가 HIS 정책으로 거부(401/403)되고 SMART 채널이 성공하면
# 세션 수명 동안 SMART 우선으로 전환(매 호출 403+재시도 이중 왕복 방지). 2026-09-03 HIS가
# "FHIR 정본=SMART Backend Services"를 레거시 차단으로 강제(전 환자 403 실측) — his-gates 합의 경로.
_FHIR_SMART_FIRST: dict[str, bool] = {"active": False}

# SMART 허용목록 밖으로 확인된 리소스(4xx) — TTL 동안 SMART 재시도 생략(이중 왕복 방지).
# HIS가 허용목록을 확장하면 TTL 경과 후 자동 재탐지(2026-09-03 실측: MedicationRequest·
# AllergyIntolerance 403·Encounter 401 — HIS에 확장 요청 발신).
_SMART_DENIED_RES: dict[str, float] = {}
_SMART_DENIED_TTL = 300.0

# ── 요청스코프 HIS 응답 메모 (P1b 위험카드 번들 전용·perf-ux-enhancement.plan §P1b) ──
# 단일 요청 안에서 카드 8종이 반복하는 동일 HIS 호출(Patient·Condition·Observation·vitals)을 1회로.
# **PHI 경계**: with 블록(요청) 수명 동안만 존재·종료 즉시 소멸 — 요청 간 공유/저장이 없어
# "PHI 캐싱 금지"의 저장이 아님(limitedFetch·keep-mounted와 동일 허용 클래스).
_MEMO: ContextVar[dict | None] = ContextVar("his_request_memo", default=None)


@contextmanager
def request_memo():
    """이 컨텍스트 안의 동일 HIS GET/SMART read를 요청 수명 메모로 중복 제거."""
    token = _MEMO.set({})
    try:
        yield
    finally:
        _MEMO.reset(token)


def _retry_after_s(r: "httpx.Response") -> float | None:
    """429 응답의 Retry-After(초) 파싱. 초 정수만 지원(HTTP-date는 무시→None). 음수/비수치→None."""
    v = r.headers.get("Retry-After")
    if not v:
        return None
    try:
        s = float(v)
        return s if s >= 0 else None
    except (ValueError, TypeError):
        return None


class HISClient:
    def __init__(self) -> None:
        self._base = settings.his_base_url.rstrip("/")
        self._token: str | None = settings.his_api_token or None
        self._client = httpx.Client(base_url=self._base, timeout=10.0)

    def _ensure_token(self, force: bool = False) -> None:
        if settings.his_api_token:  # 정적 토큰 우선
            self._token = settings.his_api_token
            return
        if not settings.his_service_email:
            return
        now = time.monotonic()
        if not force and _TOKEN_CACHE["value"] and now < _TOKEN_CACHE["exp"]:
            self._token = _TOKEN_CACHE["value"]
            return
        try:
            # HIS 정본: POST /api/v1/auth/login {email, password} -> {data:{accessToken}}
            r = self._client.post(
                "/api/v1/auth/login",
                json={"email": settings.his_service_email, "password": settings.his_service_password},
            )
            r.raise_for_status()
            data = r.json().get("data", {})
            tok = data.get("accessToken") or data.get("token")
            if tok:
                _TOKEN_CACHE["value"], _TOKEN_CACHE["exp"] = tok, now + _TOKEN_TTL
                self._token = tok
        except Exception as e:  # noqa: BLE001
            log.warning("HIS 로그인 실패: %s", e)

    def _headers(self) -> dict[str, str]:
        self._ensure_token()
        h = {"Accept": "application/json"}
        if self._token:
            h["Authorization"] = f"Bearer {self._token}"
        return h

    def _authed_get(self, path: str, params: dict | None = None, accept: str = "application/json") -> httpx.Response:
        """서킷브레이커 + 401 재인증 + 429 rate-limit 백오프. HIS 장애 시 빠른 차단(타임아웃 대기 회피).
        429는 차트 대량 동시 FHIR 호출 시 HIS rate limit(≈600/min) 순간 초과로 발생 — Retry-After/짧은
        백오프로 흡수(transient). 서킷은 429에 트립 안 함(서버 장애 아님)."""
        from ..circuit import CircuitOpen, breaker
        from ..telemetry import record_his_call
        memo = _MEMO.get()          # P1b 요청스코프 메모 — 히트는 실 HIS 호출 아님(계측 미집계)
        memo_key = ("GET", path, tuple(sorted((params or {}).items())), accept)
        if memo is not None and memo_key in memo:
            return memo[memo_key]
        record_his_call()          # P0 계측: 요청당 HIS 논리 호출 수(요청 밖이면 no-op)
        br = breaker("his")
        if not br.allow():
            raise CircuitOpen("HIS 서킷 열림(연속 실패 차단)")
        try:
            r = self._client.get(path, params=params, headers={**self._headers(), "Accept": accept})
            if r.status_code == 401 and not settings.his_api_token and settings.his_service_email:
                log.info("HIS 401 → 토큰 재인증 재시도")
                self._ensure_token(force=True)
                r = self._client.get(path, params=params, headers={**self._headers(), "Accept": accept})
            for attempt in range(2):   # 429 → 짧은 백오프 재시도(최대 2회)
                if r.status_code != 429:
                    break
                wait = min(_retry_after_s(r) or 0.4 * (attempt + 1), 2.0)
                log.info("HIS 429(rate limit) → %.1fs 후 재시도(%d/2)", wait, attempt + 1)
                time.sleep(wait)
                r = self._client.get(path, params=params, headers={**self._headers(), "Accept": accept})
            (br.record_failure if r.status_code >= 500 else br.record_success)()
            if memo is not None and r.status_code < 500:
                memo[memo_key] = r
            return r
        except Exception:
            br.record_failure()
            raise

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        r = self._authed_get(path, params)
        r.raise_for_status()
        body = r.json()
        return body.get("data", body) if isinstance(body, dict) else body

    # ── 운영 트윈 데이터 ──
    def list_beds(self) -> Any:
        return self.get("/api/v1/beds/list")

    def bed_status(self) -> Any:
        return self.get("/api/v1/beds/status")

    def wards(self) -> Any:
        return self.get("/api/v1/beds/wards")

    def active_admissions(self) -> Any:
        return self.get("/api/v1/admissions/active/list")

    def operational_stats(self, metric: str = "ward") -> Any:
        return self.get(f"/api/v1/operational-stats/{metric}")

    def admission_trends(self) -> Any:
        return self.get("/api/v1/operational-stats/admission-trends")

    def patient_flow(self) -> Any:
        return self.get("/api/v1/operational-stats/patient-flow")

    # ── 의료기기 (Phase 2, EQUIPMENT_VIEW) ──
    def list_equipment(self) -> Any:
        return self.get("/api/v1/equipment")

    def equipment_detail(self, equipment_id: str) -> Any:
        return self.get(f"/api/v1/equipment/{equipment_id}")

    def equipment_stats(self) -> Any:
        return self.get("/api/v1/equipment/stats")

    def inspections_due(self) -> Any:
        return self.get("/api/v1/equipment/inspections-due")

    # ── ICU / ER / OR (운영 확장) ──
    def icu_beds(self):
        return self.get("/api/v1/icu/beds")

    def icu_dashboard(self):
        return self.get("/api/v1/icu/dashboard")

    def icu_news2(self):
        return self.get("/api/v1/icu/alerts/news2")

    def emergency_stats(self):
        return self.get("/api/v1/emergency/stats")

    def emergency_analytics(self):
        return self.get("/api/v1/emergency/analytics")

    def surgery_rooms(self):
        return self.get("/api/v1/surgery/rooms")

    def surgery_schedule(self):
        return self.get("/api/v1/surgery/schedule")

    # ── FHIR R4 (Phase 3, 환자 트윈) ──
    def _smart_fhir_get(self, seg: str, params: dict | None) -> tuple[str, Any]:
        """SMART Backend Services 채널로 /fhir/R4/{seg} GET — 레거시 Bearer 거부(401/403) 폴백/정본 경로.
        3상태 반환으로 '리소스 거부'와 '채널 불능'을 구분(플래그 스래싱 방지):
          ("ok", body) / ("denied", status: 4xx — HIS SMART 허용목록 밖) / ("unavailable", None — 미설정·예외·5xx).
        요청스코프 메모(성공·거부 모두)·P0 계측·서킷 동일 적용. 알려진 거부 리소스는 TTL 동안 재시도 생략."""
        resource = seg.split("/", 1)[0]
        now = time.monotonic()
        if _SMART_DENIED_RES.get(resource, 0.0) > now:
            return ("denied", 403)          # TTL 내 알려진 허용목록 밖 — 이중 왕복 생략
        tok = self._smart_read_token()
        if not tok:
            return ("unavailable", None)
        from ..circuit import breaker
        from ..telemetry import record_his_call
        memo = _MEMO.get()
        memo_key = ("SMARTFB", seg, tuple(sorted((params or {}).items())))
        if memo is not None and memo_key in memo:
            return memo[memo_key]
        record_his_call()
        br = breaker("his")
        if not br.allow():
            return ("unavailable", None)    # 서킷 열림 — 호출측이 레거시/오류 표면화
        url = f"{settings.his_fhir_public_base.rstrip('/')}/{seg}"
        try:
            r = httpx.get(url, params=params, timeout=10.0,
                          headers={"Authorization": f"Bearer {tok}", "Accept": "application/fhir+json"})
        except Exception as e:  # noqa: BLE001 — 채널 불능은 레거시 오류로 표면화
            br.record_failure()
            log.warning("SMART FHIR 예외 %s: %s", seg, e)
            return ("unavailable", None)
        (br.record_failure if r.status_code >= 500 else br.record_success)()
        if r.status_code == 200:
            out = ("ok", r.json())
        elif 400 <= r.status_code < 500:
            log.warning("SMART FHIR %s → %s(허용목록 밖 추정)", seg, r.status_code)
            _SMART_DENIED_RES[resource] = now + _SMART_DENIED_TTL
            out = ("denied", r.status_code)
        else:
            log.warning("SMART FHIR %s → %s", seg, r.status_code)
            out = ("unavailable", None)
        if memo is not None and out[0] != "unavailable":
            memo[memo_key] = out
        return out

    def _fhir_get(self, seg: str, params: dict | None) -> Any:
        """FHIR R4 읽기 — 레거시 서비스 Bearer + 401/403 시 SMART 채널 폴백(성공 시 세션 수명 SMART 우선).
        HIS 'FHIR 정본=SMART Backend Services' 강제(2026-09-03·역할 게이트 8-27) 대응 — 양방향 생존.
        SMART가 '리소스 거부(denied)'여도 우선 플래그는 유지(허용목록 밖 리소스가 전 호출을
        이중 왕복으로 되돌리는 스래싱 방지) — 플래그 해제는 '채널 불능(unavailable)'일 때만."""
        if _FHIR_SMART_FIRST["active"]:
            state, body = self._smart_fhir_get(seg, params)
            if state == "ok":
                return body
            if state == "unavailable":
                _FHIR_SMART_FIRST["active"] = False   # 채널 죽음 → 레거시 복귀
            # denied → 레거시로 진행(레거시도 거부면 아래서 원 오류 표면화)
        r = self._authed_get(f"/fhir/R4/{seg}", params, "application/fhir+json")
        if r.status_code in (401, 403):
            state, body = self._smart_fhir_get(seg, params)
            if state == "ok":
                if not _FHIR_SMART_FIRST["active"]:
                    log.warning("레거시 FHIR %s(정책 거부) → SMART 채널 전환(세션 수명)", r.status_code)
                    _FHIR_SMART_FIRST["active"] = True
                return body
        r.raise_for_status()
        return r.json()

    def fhir_search(self, resource: str, **params: Any) -> Any:
        """GET /fhir/R4/{resource} → FHIR Bundle. (PHI — 일시 사용, 트윈 저장 금지)"""
        return self._fhir_get(safe_seg(resource), params)

    def fhir_read(self, resource: str, rid: str) -> Any:
        """GET /fhir/R4/{resource}/{id} → 단일 리소스(PHI, 일시)."""
        return self._fhir_get(f"{safe_seg(resource)}/{safe_seg(rid)}", None)

    # ── SMART Backend Services 읽기 채널 (HIS #9~12·PR445) ──
    def _smart_read_token(self) -> str | None:
        """client_credentials(system/*.read) 토큰. secret 미설정 시 None(SMART read 비활성·사전배선)."""
        if not settings.his_smart_read_client_secret:
            return None
        now = time.monotonic()
        if _SMART_READ_CACHE["value"] and now < _SMART_READ_CACHE["exp"]:
            return _SMART_READ_CACHE["value"]
        import base64
        auth = base64.b64encode(
            f"{settings.his_smart_read_client_id}:{settings.his_smart_read_client_secret}".encode()).decode()
        try:
            r = httpx.post(settings.his_oauth_token_url,
                           data={"grant_type": "client_credentials", "scope": settings.his_smart_read_scopes},
                           headers={"Authorization": f"Basic {auth}",
                                    "Content-Type": "application/x-www-form-urlencoded"}, timeout=10.0)
            if r.status_code in (200, 201) and "access_token" in r.json():  # HIS는 201 반환
                body = r.json()
                _SMART_READ_CACHE["value"] = body["access_token"]
                _SMART_READ_CACHE["exp"] = now + min(float(body.get("expires_in", 300)) - 30, _TOKEN_TTL)
                return _SMART_READ_CACHE["value"]
            log.warning("SMART read 토큰 실패: %s", r.status_code)
        except Exception as e:  # noqa: BLE001
            log.warning("SMART read 토큰 예외: %s", e)
        return None

    def smart_fhir_search(self, resource: str, **params: Any) -> Any | None:
        """SMART FHIR 읽기(system/*.read) — his_fhir_public_base 대상. 미설정/실패 시 None(사전배선·무영향).
        신규 리소스(Procedure·child-pugh Observation·GCS/ACVPU) 소비용으로 출발 — v1.20.87부터는
        fhir_search/read도 같은 SMART 채널을 정본으로 사용(_fhir_get·레거시는 폴백)."""
        tok = self._smart_read_token()
        if not tok:
            return None
        from ..circuit import CircuitOpen, breaker
        from ..telemetry import record_his_call
        memo = _MEMO.get()          # P1b 요청스코프 메모(SMART read 동일 적용)
        memo_key = ("SMART", resource, tuple(sorted(params.items())))
        if memo is not None and memo_key in memo:
            return memo[memo_key]
        record_his_call()          # P0 계측: 요청당 HIS 논리 호출 수(요청 밖이면 no-op)
        br = breaker("his")
        if not br.allow():
            raise CircuitOpen("HIS 서킷 열림(연속 실패 차단)")
        url = f"{settings.his_fhir_public_base.rstrip('/')}/{safe_seg(resource)}"
        try:
            r = httpx.get(url, params=params, timeout=10.0,
                          headers={"Authorization": f"Bearer {tok}", "Accept": "application/fhir+json"})
            (br.record_failure if r.status_code >= 500 else br.record_success)()
            if r.status_code == 200:
                body = r.json()
                if memo is not None:
                    memo[memo_key] = body
                return body
            log.warning("SMART FHIR read %s → %s", resource, r.status_code)
            if memo is not None and r.status_code < 500:
                memo[memo_key] = None
            return None
        except Exception:
            br.record_failure()
            raise

    # ── 트윈 전용 HIS 엔드포인트 (HIS팀 신설, FHIR 아님) ──
    def twin_consent(self, pid: str) -> dict:
        """트윈/AI 활용 동의 상태. → {patientId, consented:bool, recorded:bool}."""
        c = self.get(f"/api/v1/twin/consent/{safe_seg(pid)}")
        return c if isinstance(c, dict) else {}

    def twin_vitals(self, pid: str) -> dict:
        """일반병동 활력+NEWS2. HIS가 동의로 게이트 — 미동의 시 403.
        반환: {status: ok|consent_required, data?}."""
        r = self._authed_get(f"/api/v1/twin/vitals/{safe_seg(pid)}")
        if r.status_code == 403:
            return {"status": "consent_required"}
        r.raise_for_status()
        b = r.json()
        return {"status": "ok", "data": (b.get("data", b) if isinstance(b, dict) else b)}

    def twin_imaging(self, pid: str) -> dict:
        """환자 영상 study 목록(A4-1, HIS DicomStudy = MRN↔StudyInstanceUID). 동의 게이트(403).
        반환: {status: ok|consent_required, studies:[{studyUid, modality, studyDate, ...}]}.
        studyUid로 트윈이 Orthanc DICOMweb 직조회."""
        r = self._authed_get(f"/api/v1/twin/imaging/{safe_seg(pid)}")
        if r.status_code == 403:
            return {"status": "consent_required"}
        r.raise_for_status()
        b = r.json()
        data = b.get("data", b) if isinstance(b, dict) else b
        return {"status": "ok", "studies": data if isinstance(data, list) else []}

    @staticmethod
    def bundle_total(bundle: Any) -> int:
        return int(bundle.get("total", 0)) if isinstance(bundle, dict) else 0

    @staticmethod
    def bundle_resources(bundle: Any) -> list:
        if not isinstance(bundle, dict):
            return []
        return [e.get("resource", {}) for e in bundle.get("entry", []) if isinstance(e, dict)]

    def ping(self) -> bool:
        try:
            r = self._client.get("/health", timeout=5.0)
            return r.status_code == 200
        except Exception:  # noqa: BLE001
            return False
