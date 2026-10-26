"""환경설정 (pydantic-settings로 .env / 환경변수 로드)."""
from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # 역할: api | worker
    twin_role: str = "api"
    twin_log_level: str = "INFO"

    # API 보안 (P0): 보호 라우트는 Bearer 또는 X-API-Key 필요
    twin_api_key: str = ""
    # HIS launch/CDS 공유 비밀 (HMAC) — 차트 launch 토큰 발급·CDS Hooks 인증
    twin_launch_secret: str = ""
    # 신원 헤더 서명 강제 (A1/A2) — 프록시가 X-Twin-User/Role을 HMAC(twin_api_key) 서명해 전송,
    # 백엔드가 검증 실패 시 위조로 보고 신원 스트립(익명 강등). 프록시 경유 아닌 직접 위조 차단.
    # 점진 배포: 기본 False(검증만·무회귀)→프록시 서명 확인 후 True(스트립 활성). MCP(/mcp)는 예외.
    twin_identity_enforce: bool = True  # 공개판: 기본 켬 — 웹 프록시가 서명을 붙인다. 프록시를 거치지 않는 구성에서만 끈다
    twin_web_base_url: str = "https://twin.example.org"
    # CORS 허용 오리진 (쉼표구분). 비우면 cross-origin 차단(동일 출처/nginx 프록시는 영향 없음)
    twin_cors_origins: str = ""

    # 트윈 저장소
    twin_database_url: str = "postgresql+psycopg://twin@twin-postgres:5432/twin"  # 공개판: 비밀번호는 TWIN_DATABASE_URL 로 넣는다
    twin_redis_url: str = "redis://twin-redis:6379/0"

    # A3: DB 커넥션 풀(postgresql 한정 적용·sqlite는 무시). SSE는 커넥션 미점유(스냅샷당 open/close).
    db_pool_size: int = 10
    db_max_overflow: int = 20
    db_pool_recycle: int = 1800            # 30분 — 유휴 커넥션 재활용(stale 방지)
    # B2: 전역 알림 집계(compute_alerts) 읽기 캐시 TTL(초). 0=무캐시. reconcile(부수효과)는 항상 fresh.
    alerts_cache_ttl: float = 3.0
    # 코호트 집계(병동 위험분포·궤적) 캐시 TTL(초) — 비PHI 슬로무빙 집계·환자별 trajectory 계산 비쌈. 0=무캐시.
    kpi_cohort_cache_ttl: float = 30.0
    # compute_summary(전 트윈 로드) 읽기 캐시 TTL(초) — /metrics 전용. 스트림(_snapshot)은 미사용(fresh 유지). 0=무캐시.
    summary_cache_ttl: float = 5.0

    # HIS (Hospital RUN) — 로그인은 email 기반
    his_base_url: str = "http://host.docker.internal:4000"
    his_api_token: str = ""
    his_service_email: str = ""
    his_service_password: str = ""
    his_fhir_base_url: str = "http://host.docker.internal:4000/fhir/R4"

    # SMART on FHIR write-back (A4-3) — client_credentials 토큰으로 RiskAssessment write.
    twin_smart_client_id: str = "twin-weve-smart"
    twin_smart_client_secret: str = ""
    his_oauth_token_url: str = "https://his.example.org/oauth2/token"
    his_fhir_public_base: str = "https://his.example.org/fhir/R4"

    # SMART Backend Services 읽기 채널(HIS #9~12·PR445) — client_credentials system/*.read.
    # secret 미설정 시 SMART read 비활성(사전배선)·기존 서비스-Bearer FHIR 경로 무영향.
    his_smart_read_client_id: str = "twin-weve-smart"
    his_smart_read_client_secret: str = ""
    his_smart_read_scopes: str = ("system/Procedure.read system/Condition.read "
                                  "system/Observation.read system/Patient.read")

    # PACS (Orthanc DICOMweb)
    orthanc_dicomweb_url: str = "https://his.example.org/dicom-web"
    orthanc_username: str = "admin"
    orthanc_password: str = ""

    # 메디컬 AI (WeRU.B)
    ai_base_url: str = "https://example.org/ollama"
    ai_medical_key: str = ""
    ai_api_key: str = ""

    # LLM 챗 추론 고정값 (식약처 LLM 가이드라인 §11 "제조사가 고정한 호출값")
    # ─ 서버 기본값 의존 금지: 미지정 시 비결정적(실측 temp=1 → 동일 입력 3회 = 3가지 출력).
    # ─ **결정성의 수단은 seed 고정이지 temperature=0이 아니다**(프로덕션 실측 근거):
    #     temperature=0 : 결정적이나 qwen2.5가 **한국어→중국어 언어 붕괴 + JSON 배열 미닫힘**
    #                     → cautions/guidance 유실([표7-2] 임상 중요정보 누락). 채택 불가.
    #     temp 0.2+seed : 3회 반복 **완전 동일**(결정성) + JSON 유효(cautions 2·guidance 4).
    #   → greedy decoding이 "가장 보수적"이라는 가정은 이 모델에서 반증됨. 값 변경 시 재실측 필수.
    # ─ 변경 시 PCCP §1.1 L5(추론 파라미터) 판단 대상 → changelog 기록 필수.
    # ─ 모델 교체는 L1(FM 세대교체) 별도 판단 — 파라미터 고정과 **분리**해 변경할 것.
    # ─ **모델 교체 시 캐시 상태 통제 필수**(v1.20.62→63 롤백 → v1.20.64 원인 규명):
    #   14b 비결정의 실제 원인은 표본 수가 아니라 **KV/프리픽스 캐시 콜드/웜 상태**였다
    #   (AI 서버 조사: 순차 8회 중 **첫 호출만 다르고 이후 7회 동일**·NUM_PARALLEL은 무관).
    #   갈리려면 ①캐시 상태 흔들림 ②증폭할 생성 길이(2048) 두 조건이 동시 필요.
    #   실측 재확인(웜): 14b·7b 모두 **여러 환자 교차 3사이클에서 전건 결정적**.
    #   → 재현성 측정은 **워밍업 1회 후** 수행할 것. N만 늘리는 것은 해법이 아니다.
    ai_chat_model: str = "qwen2.5:7b"        # v1.20.63 **롤백**: 14b는 seed 고정에도 비결정(아래)
    # 상용 LLM 버전 고정(신청서 §12) — R2 회신 digest. `/api/models/routing` 폴링으로 드리프트 감지:
    # 라이브 digest ≠ 이 값이면 모델 교체(=[표8-1] 변경 판단 대상). 빈 값이면 검증 스킵(미확정).
    ai_chat_model_digest: str = "845dbda0ea48"   # qwen2.5:7b digest (롤백·2026-07-21)
    llm_model_check_hours: int = 6               # 라우팅 폴링 주기(모델 교체는 빈번치 않음·요청 ③)
    ai_chat_temperature: float = 0.2         # 0 금지(위 실측) — 낮되 언어·구조 안정 구간
    ai_chat_top_p: float = 1.0
    ai_chat_seed: int = 42                   # 결정성의 실제 수단(AI 서버 R3: seed 적용됨)
    ai_chat_max_tokens: int = 2048           # 잘림 시 finish_reason=length 경고([표7-2] 누락 감시)

    # 튜닝
    ingest_interval_sec: int = 60
    sim_max_concurrent: int = 1

    # PdM (Phase 2 예지보전 룰)
    pdm_maint_interval_days: int = 180   # 권장 정비 주기
    pdm_inspection_soon_days: int = 14   # 점검 임박 기준

    # 환자 트윈 (Phase 3, 하이브리드 PHI)
    patient_ingest_enabled: bool = True
    patient_require_consent: bool = False  # FHIR Consent 운영 확인(Q2) 후 true 권장

    # 알림 (운영 성숙화) — 비PHI 알림만 외부 전송. 비우면 로그만.
    twin_alert_webhook: str = ""

    # W.Channel(슬랙 호환) 서명 발신 — HMAC-SHA256(X-HIS-Signature). HIS 6종 웹훅과 동일 검증.
    # webhook 비우면 미발신. secret 비우면 무서명 발송(W.Channel enforce 전 log-only 단계).
    twin_wchannel_webhook: str = ""
    twin_wchannel_secret: str = ""
    twin_wchannel_link_base: str = ""  # title_link 베이스(선택). 비우면 링크 생략.

    # Redis 큐 키
    sim_queue_key: str = "twin:sim:queue"

    # Pulse 생리엔진(SOUP-18·POC 조건부 채택) — 비동기 악화예측·치료 What-if.
    # 별도 컨테이너(pulse-poc, twin-net 내부 DNS) HTTP 소비. flag off 기본 → 미설정 시 503(무영향).
    pulse_base_url: str = "http://pulse-poc:8300"
    pulse_enabled: bool = False
    pulse_max_horizon_s: int = 1800      # 호출시간 바운드(FMEA F19) — sim wall≈horizon/12
    pulse_default_sample_s: int = 30

    # MCP-FHIR 질의 서버(mcp-fhir-server.plan) — 기존 읽기 표면을 MCP 도구로 노출.
    # 외부 임상 LLM 에이전트가 표준 프로토콜로 트윈/HIS 질의. flag off 기본 → /mcp 미마운트(무회귀).
    # 신뢰경계: 전송 api-key(twin_api_key 재사용)·PHI 도구 admin(X-Twin-Role)·전건 감사·읽기 전용.
    mcp_enabled: bool = False
    mcp_dns_rebinding_protection: bool = True   # DNS 리바인딩 보호(내부 전용이라도 기본 ON)
    mcp_allowed_hosts: str = "twin-api:8000,localhost,localhost:*,127.0.0.1,127.0.0.1:*"
    # 쓰기(writeback) 도구 — HIS FHIR write는 최고위험. 별도 게이트: off면 도구 미등록(읽기 전용 유지).
    # on이어도 ①per-user SMART 세션(user_token) ②confirm=true 명시 ③admin ④감사 4중 게이트.
    mcp_writeback_enabled: bool = False
    # ★정책(관리 기능): 외부 LLM 에이전트에 반환하는 MCP 응답의 **직접 식별자 비식별**.
    #  결정(조직·법무)=외부 에이전트가 원내 인증인가 제3자 클라우드인가·name/mrn 필요 여부.
    #  집행(코드)=기본 True(안전·이름/MRN/주소/전화/주민번호 마스킹). 끄면(False) "외부 전송 시
    #  비식별" 원칙 예외이므로 startup 경고 로그 + 응답 meta.deidentified=False로 명시(감사 가능).
    #  ※ 완전한 비식별(HIPAA Safe Harbor 18종)이 아니라 **명백한 직접 식별자 제거** — 한계 인지.
    mcp_deidentify: bool = True

    # X1 운영 단기예측 (확장 v2 P1) — 운영지표 한정, 임상 판단 아님
    forecast_enabled: bool = True
    forecast_interval_sec: int = 900
    forecast_min_days: float = 2.0        # 미만이면 naive 폴백 + insufficientHistory
    forecast_saturation_alert_h: int = 12  # 포화 예측 알림 사전 시간
    bed_capacity_threshold: float = 0.9    # 병상 포화 임계 (알림 룰·포화 ETA 공용)

    # X2 환자 위험 궤적 감지
    traj_window_hours: int = 24
    traj_min_points: int = 8
    traj_slope_threshold: float = 0.15     # riskScore /day
    traj_worklist_weight: float = 0.3

    # X3 SSE 실시간 대시보드
    stream_max_clients: int = 20

    # S2 twin_states 보존정책
    twin_state_retention_days: int = 730

    # X4 알림 라우팅 (P2) — 채널 비밀은 .env, DB엔 참조키만
    alert_dedup_default_min: int = 30
    alert_escalation_poll_sec: int = 60
    twin_ch_slack: str = ""       # Apprise URL
    twin_ch_ntfy: str = ""
    twin_ch_brief: str = ""       # 브리핑 채널

    # X5 운영 브리핑 (P2)
    briefing_times: str = "07:00,19:00"   # 쉼표구분, briefing_tz 기준
    briefing_tz: str = "Asia/Seoul"

    # X6 시뮬 시나리오 (P2)
    or_optimize_max_sec: float = 10.0     # CP-SAT 시간 상한
    sim_scenario_max: int = 100
    # 자원 고갈 방어 (code-analyzer H1/H2) — 잡 입력 상한
    sim_max_horizon_hours: int = 720      # DES horizon 상한(30일)
    sim_max_arrival_per_hour: float = 200.0
    or_max_cases: int = 200               # CP-SAT 모델 크기 상한
    or_max_rooms: int = 50

    # 위험모델 드리프트 모니터 (거버넌스 §5) — TwinState 파생위험 분포 PSI, 비PHI
    drift_enabled: bool = True
    drift_interval_hours: int = 24

    # X9 감사 이상탐지 (P3) — 규칙 기반, ML 불요
    audit_anomaly_enabled: bool = True
    audit_anomaly_poll_sec: int = 300
    audit_burst_window_min: int = 10
    audit_burst_distinct: int = 20
    audit_volume_threshold: int = 100
    audit_offhours_threshold: int = 15
    audit_quiet_start: int = 22           # 시(audit_quiet_tz)
    audit_quiet_end: int = 7
    audit_quiet_tz: str = "Asia/Seoul"
    audit_anomaly_whitelist: str = ""     # 쉼표구분 actor_uid (분석 제외)
    audit_anomaly_admin_channels: str = ""  # audit_anomaly는 이 채널로만 전송(F3)

    # X7 RAG 팀 공유·근거 (P3)
    knowledge_default_dept: str = "general"
    evidence_enabled: bool = True
    # 근거 관련성 임계 — [표7-1] 오인용 방지.
    # **1순위: `confidence`(0~1 코사인 유사도·AI 서버 v2.124.17 신설)**.
    #   프로덕션 실측(2026-07-21): 임상 키워드 **0.503~0.715** vs 무의미·어휘 노이즈 **0.402~0.474**
    #   → 갭 중앙 **0.49** 채택. (서버 LLM 컨텍스트 게이트는 0.45이나, **화면에 "근거"로 표시**하는
    #    트윈은 더 엄격해야 함 — 무관 근거 표시는 오인용이고, 빈 배열은 안전한 실패이므로.)
    # **폴백: `relevance`** — confidence 미제공(구버전) 시에만 사용. 단 relevance는 **RRF 순위 점수**
    #   ×100이라 유사도 정보가 없어(AI 서버 회신 S2) 무의미 입력도 1.5를 받는다 → 완화 효과만 있음.
    evidence_min_confidence: float = 0.49
    evidence_min_relevance: float = 1.3

    # X8 기기 정밀화 (P3)
    pdm_failure_rate_weight: float = 0.2
    # #5 사용강도 가중(HIS usageSummary 노출 시) — 룰 기반·운영 튜닝 가능. ref_hours에서 full weight.
    pdm_usage_weight: float = 0.15
    pdm_usage_ref_hours: float = 2000.0

    # 환자 아바타 (B단계 — 다장기 3D + Patient-360 오버레이)
    avatar_enabled: bool = True

    # 데모 전용: 검사 단일시점 → 합성 과거 이력 보강(플로우시트 시연). 기본 OFF.
    # 실 HIS 데이터 불변 · 합성 포인트는 demo=True 라벨 · 운영에선 절대 활성 금지.
    demo_lab_history: bool = False

    # R2 영상 메시 스테이징 (CT→NIfTI.gz 서명 URL → AI lungs PoC)
    mesh_stage_enabled: bool = True
    mesh_stage_ttl_sec: int = 600          # 서명 URL TTL(10분)
    mesh_stage_public_base: str = ""       # AI가 페치할 베이스(예: https://twin.example.org/api/twin), 비우면 상대경로
    # C단계 organ-mesh glTF 프록시 SSRF 가드 — AI가 준 mesh_url의 허용 호스트(쉼표구분, 접미사 매칭).
    # AI base 호스트는 자동 허용. 객체스토리지(presigned) 호스트만 추가 지정. 사설/메타데이터 IP는 항상 차단.
    mesh_url_allow_hosts: str = "wasabisys.com,amazonaws.com,r2.cloudflarestorage.com"


settings = Settings()
