# Design: Phase 0 플랫폼 백본 + Phase 1 병원 운영 트윈

> PDCA Phase: **Design**
> Level: **Enterprise**
> Status: **Reviewed (v0.2)** — design-validator 72/100 검증 후 Critical/Warning 반영
> 작성일: 2026-06-08
> 관련: [Plan](../../01-plan/medical-digital-twin-platform.md) · [연동 레퍼런스](../../01-plan/integration-references.md)
> 범위: Phase 0(공통 플랫폼 백본) + Phase 1(병원 운영/시설 트윈). Phase 2~4는 본 백본 위 확장.
>
> **Version History**
> | ver | 일자 | 변경 |
> |-----|------|------|
> | v0.1 | 2026-06-08 | 초안(아키텍처/컴포넌트/시퀀스) |
> | v0.2 | 2026-06-08 | 검증 반영: API 상세·데이터 모델 스키마·NFR·영상 PHI 비식별·에러처리·테스트·규제 추적성·KPI 산식 추가(§8~§14) |
> | v0.4 | 2026-06-08 | **아키텍처 확정** — 트윈=분리형 별도 서비스(Python/FastAPI+SimPy), HIS 자산 소비. [ADR-001](../ADR-001-separate-twin-service.md) 채택. HIS에 기존 트윈 모듈 존재 확인([HIS 검증](../../01-plan/his-data-verification.md)) |
>
> 🚨 **정본 안내 (v0.4)**: 본 문서 v0.2의 K8s/Terraform/Kafka/Neo4j/KServe 전제는 폐기(향후 클라우드 이전 참고용).

---

## 1. 설계 목표 & 범위

| 구분 | 포함 (In) | 제외 (Out) |
|------|-----------|------------|
| Phase 0 | 통합 레이어, 트윈 코어, 시뮬레이션 오케스트레이션, 시각화 SDK, 컴플라이언스/보안 | 환자/기기/장기 트윈 도메인 로직 |
| Phase 1 | 병원 운영 트윈(병상·응급실·수술실·동선), DES 시뮬레이터, 운영 대시보드 | IoT 기기 트윈(P2), 물리해석(P4) |

**설계 원칙**
- 표준 우선: FHIR · DICOMweb · IHE · MQTT/OPC-UA · IFC
- 기존 자산(HIS/PACS/AI)은 연동만 — 재구현 금지
- 보안/컴플라이언스는 횡단 관심사로 모든 서비스에 강제
- 트윈 코어는 도메인 불문 공통 — 버티컬은 플러그인 형태로 확장

---

## 2. 전체 아키텍처 (C4 - Container 수준)

```
┌────────────────────────── 외부 기존 자산 ──────────────────────────┐
│   HIS(FHIR API)      PACS(DICOMweb)     Medical AI(KServe/Triton)   │
│   의료기기(MQTT/OPC-UA)        BIM/IFC 파일                          │
└────────┬───────────────┬──────────────────┬───────────────┬────────┘
         │               │                  │               │
┌────────▼───────────────▼──────────────────▼───────────────▼────────┐
│                    ① 통합 레이어 (Integration)                       │
│  fhir-connector  dicomweb-connector  ai-orchestrator  iot-gateway   │
│  bim-importer        (정규화 → 내부 Canonical Event 변환)            │
└────────────────────────────┬───────────────────────────────────────┘
                             │  (Kafka: canonical events)
┌────────────────────────────▼───────────────────────────────────────┐
│                       ② 트윈 코어 (Twin Core)                        │
│  twin-registry │ twin-state-store(시계열) │ event-stream │ graph-svc │
└────────────────────────────┬───────────────────────────────────────┘
                             │
┌────────────────────────────▼───────────────────────────────────────┐
│              ③ 시뮬레이션/분석 오케스트레이션 (Sim Engine)            │
│  sim-orchestrator │ DES-runner(P1) │ ai-inference-caller │ job-queue │
└────────────────────────────┬───────────────────────────────────────┘
                             │  (API Gateway / BFF)
┌────────────────────────────▼───────────────────────────────────────┐
│         ④ 시각화 (3D viz SDK + 운영 대시보드, Next.js)               │
└─────────────────────────────────────────────────────────────────────┘
   ⑤ 컴플라이언스/보안 레이어 — 위 ①~④ 전 구간 횡단 (IAM/감사/암호화/비식별)
```

- **배포**: Kubernetes(EKS/GKE 등), 마이크로서비스, 멀티테넌트(테넌트=병원).
- **IaC**: Terraform. 의료 데이터 리전 분리, 네트워크 정책으로 PHI 격리.

---

## 3. Phase 0 — 공통 플랫폼 백본 설계

### 3.1 통합 레이어 (Integration)
| 서비스 | 책임 | 핵심 기술 |
|--------|------|-----------|
| `fhir-connector` | HIS의 FHIR API 폴링/구독 → Canonical Event 변환 | FHIR R4 client, FHIR Subscription, HAPI |
| `dicomweb-connector` | PACS QIDO-RS 검색 + WADO-RS 조회, 영상 메타 적재 | DICOMweb client, dcm4chee(미지원 PACS 시 게이트웨이) |
| `ai-orchestrator` | 보유 AI 모델 추론 호출 + 결과 표준화 | KServe/Triton client, IHE AIW-I 흐름 |
| `iot-gateway` | 의료기기 텔레메트리 수집(P2 본격) | MQTT/OPC-UA |
| `bim-importer` | 병원 시설 IFC 임포트 → 공간 그래프 | IFC parser |

**Canonical Event 모델 (내부 정규 포맷)**: 모든 커넥터는 외부 포맷을 내부 표준 이벤트로 변환해 Kafka에 발행.
```jsonc
{
  "eventId": "uuid",
  "tenantId": "hospital-001",
  "twinType": "patient|device|facility|organ",
  "twinId": "bed-3F-12",
  "source": "HIS|PACS|AI|IOT|BIM",
  "observationType": "fhir.Observation|dicom.SR|ops.bed_status|...",
  "payloadRef": "s3://... or inline",
  "phi": true,
  "timestamp": "ISO-8601"
}
```

**AI 결과 통합 경로 (IHE 준수)**
- 영상 AI: 결과 → **DICOM SR** 생성 → PACS STOW-RS 저장 + **FHIR Observation** 변환 → 트윈 코어 반영 (이중 경로)
- 위험예측/NLP: **FHIR Observation/DocumentReference** → 트윈 상태 반영

### 3.2 트윈 코어 (Twin Core)
| 서비스 | 책임 | 저장소 |
|--------|------|--------|
| `twin-registry` | 트윈 인스턴스 등록/메타/관계 정의 | PostgreSQL |
| `twin-state-store` | 시계열 상태 저장/조회 | TimescaleDB / InfluxDB |
| `event-stream` | 이벤트 버스 | Kafka |
| `graph-svc` | 트윈 간 관계(환자-병상-기기-시설) 질의 | Neo4j (선택) |

**Twin 메타 모델 (공통)**
```jsonc
{
  "twinId": "bed-3F-12",
  "twinType": "facility",
  "tenantId": "hospital-001",
  "model": "bed.v1",          // 도메인 모델 버전
  "relations": [{"rel":"located_in","target":"ward-3F"}],
  "currentState": { "...": "최신 상태 스냅샷" },
  "dataSources": ["HIS","IOT"]
}
```

### 3.3 시뮬레이션/분석 오케스트레이션
- `sim-orchestrator`: 시뮬레이션 잡 정의/스케줄/결과 수집. 잡 큐(예: Celery/Argo Workflows).
- `ai-inference-caller`: KServe InferenceService 호출 추상화(모델 레지스트리 매핑).
- `DES-runner`: 이산사건 시뮬레이션 실행 워커(Phase 1 상세는 §4).

### 3.4 시각화 레이어
- **운영 대시보드**: Next.js(App Router) + 차트(실시간 KPI).
- **3D 뷰**: Three.js(시설/동선) — IFC 기반 병원 공간 렌더, 트윈 상태 오버레이.
- API: BFF(Backend-for-Frontend) → API Gateway → 내부 서비스.

### 3.5 컴플라이언스/보안 레이어 (횡단, 1일차 필수)
| 관심사 | 설계 |
|--------|------|
| 인증/인가 | OIDC(Keycloak 등) + RBAC(admin/clinician/ops/auditor) + 멀티테넌트 격리 |
| 암호화 | 전송(TLS), 저장(KMS 기반 at-rest), PHI 필드 레벨 암호화 |
| 비식별화 | 분석/시뮬레이션 입력 시 가명처리 파이프라인 |
| 감사 | 모든 PHI 접근 append-only 감사 로그(WORM 저장) |
| 동의 | 환자 동의 상태를 FHIR Consent로 연동(P3 본격) |
| 규제 | 개인정보보호법·의료법·(임상시)식약처 SaMD / HIPAA·GDPR·IEC 62304 |

---

## 4. Phase 1 — 병원 운영/시설 트윈 설계

### 4.1 도메인 트윈 모델
| 트윈 타입 | 예시 ID | 상태 속성 | 데이터 소스 |
|-----------|---------|-----------|-------------|
| Ward(병동) | `ward-3F` | 점유율, 가용 병상 수 | HIS(ADT), IFC |
| Bed(병상) | `bed-3F-12` | 점유/공실/청소중, 환자 ref | HIS(ADT-FHIR) |
| ER(응급실) | `er-main` | 대기 인원, 평균 대기시간, 중증도 분포 | HIS |
| OR(수술실) | `or-2` | 스케줄, 가동률, turnover 시간 | HIS(스케줄) |
| Flow(동선) | `path-er-ct` | 통과량, 병목 | IFC + 이벤트 |

### 4.2 이산사건 시뮬레이션(DES) 설계
- **목적**: "병상 추가/스케줄 변경/인력 재배치 시 대기시간·회전율이 어떻게 변하나?" what-if.
- **엔진**: Python SimPy 기반 `DES-runner` (컨테이너 워커, sim-orchestrator가 잡 투입).
- **입력**: HIS 과거 실적(도착률·재원기간 분포) + 시나리오 파라미터.
- **출력**: KPI 예측(병상 회전율, ER 평균 대기, OR 가동률) → twin-state-store 저장 → 대시보드.
- **AI 연계**: 보유 "장비/운영 예측" + "임상 위험 예측(재입원)" 모델을 도착률/재원 예측 입력으로 활용(ai-inference-caller).

**보유 AI 4종의 Phase 배치 (Plan 후퇴 방지)**
| AI 모델 | P1(운영) | 위임 |
|---------|:--------:|------|
| 장비/운영 예측 | ✅ 활용 | — |
| 임상 위험 예측(재입원·악화) | ✅ 활용(재원/도착 예측) | P3에서 환자 단위 본격 |
| 영상 판독/검출 | ❌ 미활용 | **P3/P4 위임** (P1은 영상 무관) |
| 자연어/문서(NLP) | △ 선택(진료기록→재원 사유 분류, 후순위) | P3에서 본격 |
> P0 통합 레이어는 4종 모두를 수용하도록 `ai-orchestrator`를 모델-불문 설계. P1 런타임 의존은 운영·위험 예측 2종.

### 4.3 핵심 시퀀스 — 실시간 병상 현황 + What-if
```
[HIS] --(FHIR ADT Observation)--> fhir-connector
   --> Kafka(canonical) --> twin-state-store(bed 상태 갱신)
   --> dashboard(실시간 병상 맵)

[운영자] --(what-if 시나리오)--> BFF --> sim-orchestrator
   --> DES-runner(SimPy 실행, AI 예측 입력 결합)
   --> 결과 KPI --> twin-state-store --> dashboard(시나리오 비교)
```

### 4.4 주요 API (상세)

**공통 규약**
- 인증: `Authorization: Bearer <OIDC JWT>` 필수. 테넌트는 토큰 claim `tenant_id`로 강제(요청 바디 무시).
- 표준 성공 응답: `{ "data": <payload>, "meta": { "page": 1, "size": 50, "total": 320 } }`
- 표준 에러 응답: `{ "error": { "code": "TWIN_NOT_FOUND", "message": "...", "details": {} } }`
- 상태코드: 200/201/202(잡 수락)/400/401/403/404/409/422/429/500
- 페이지네이션: `?page=&size=` (size 기본 50, 최대 200), 정렬 `?sort=field:asc`
- 에러코드(구현 정합): `UNAUTHENTICATED, API_KEY_NOT_CONFIGURED, VALIDATION_ERROR, TWIN_NOT_FOUND, INVALID_SCENARIO, SIM_JOB_NOT_FOUND, INTERNAL` (잡 실패는 `SimJob.status=failed` + `error` 필드)
- 인증: `Authorization: Bearer <TWIN_API_KEY>` 또는 `X-API-Key`. `/health`(liveness)만 공개.

| Method | Endpoint | 핵심 Request | 핵심 Response(data) |
|--------|----------|--------------|---------------------|
| GET | `/api/v1/twins?type=bed&ward=3F&page=&size=` | query | `[{twinId,twinType,model,currentState,relations}]` |
| GET | `/api/v1/twins/{twinId}` | path | `{twinId, ...meta, currentState}` |
| GET | `/api/v1/twins/{twinId}/state?from=&to=&step=` | path+query(ISO8601) | `[{ts, state}]` (시계열) |
| POST | `/api/v1/simulations` | `{scenario_type:"bed_capacity", params:{add_beds:10, horizon_hours:168}}` | `202 {job_id, status:"queued"}` |
| GET | `/api/v1/simulations/{jobId}` | path | `{jobId, status, progress, result?:{kpi:{...}}}` |
| GET | `/api/v1/kpi/ops?metric=bed_turnover&from=&to=&ward=` | query | `{metric, value, baseline, unit, window}` |

> OpenAPI 3.1 스펙은 Do 단계에서 `openapi.yaml`로 산출(본 표가 그 기준).

---

## 5. 기술 스택 (제안)

| 레이어 | 선택(안) |
|--------|----------|
| 런타임/언어 | 백엔드: Go/Python(FastAPI), 시뮬: Python(SimPy) |
| 프론트 | Next.js(App Router) + TypeScript + Three.js |
| 메시징 | Kafka |
| 저장 | PostgreSQL(레지스트리), TimescaleDB(시계열), S3(객체/영상), Neo4j(관계, 선택) |
| AI 서빙 | KServe + Triton (연동) |
| 인프라 | Kubernetes + Terraform, OIDC(Keycloak) |
| 관측성 | OpenTelemetry + Prometheus + Grafana, 구조화 JSON 로깅(Zero Script QA 연계) |

---

## 6. 미결정/확인 필요 (Open Questions)

| # | 항목 | 영향 | 확인 대상 |
|---|------|------|-----------|
| Q1 | PACS의 **DICOMweb 지원 여부** | dicomweb-connector vs 게이트웨이 도입 | PACS 벤더 |
| Q2 | AI 모델 **서빙 방식**(REST/gRPC/모델서버) | ai-inference-caller 어댑터 | AI팀 |
| Q3 | AI 모델별 **입출력 스키마** | Canonical Event 매핑 | AI팀 |
| Q4 | HIS FHIR **버전(R4 등) & Subscription 지원** | 실시간 vs 폴링 | HIS팀 |
| Q5 | 멀티테넌트 격리 수준(논리 vs 물리 DB) | 보안/비용 | 보안/인프라 |

---

## 7. 구현 순서 (Do 단계 입력)

1. **인프라 스캐폴딩**: K8s + Terraform + 기본 IAM/관측성
2. **트윈 코어 최소**: twin-registry + twin-state-store + event-stream(Kafka)
3. **fhir-connector**: HIS FHIR → Canonical Event → 병상 상태 적재
4. **운영 대시보드 MVP**: 실시간 병상/ER 현황
5. **DES-runner + sim-orchestrator**: What-if 시뮬레이션
6. **ai-inference-caller**: 운영/위험 예측 모델 연계
7. **컴플라이언스 강화**: 감사로그·비식별·RBAC 전 구간 적용

---

## 8. KPI 산식 & 베이스라인 (Plan KPI 추적)

| KPI | 산식 | 단위 | 데이터원 | 베이스라인 측정 |
|-----|------|------|----------|------------------|
| 병상 회전율 | (기간 내 퇴원 환자수) / (운영 병상수) | 회/병상·기간 | HIS ADT(입·퇴원) | 도입 전 3개월 HIS 실적 평균 |
| ER 평균 대기시간 | mean(진료시작시각 − 내원접수시각) | 분 | HIS ER 이벤트 | 동일 |
| OR 가동률 | (실제 수술시간 합) / (가용 OR 시간) | % | HIS 수술 스케줄 | 동일 |
| 동선 병목 지수 | max(구간 통과량 / 구간 용량) | 비율 | IFC + 이벤트 | 시뮬레이션 캘리브레이션 |

- 목표값: 도입 6개월 내 ER 대기 −15%, OR 가동률 +10%p (협의 후 확정 — Q9).
- 모든 KPI는 baseline 대비 delta로 대시보드 표기, what-if 결과와 동일 산식 사용.

## 9. 데이터 모델 정식화 (스키마)

### 9.1 Twin 메타 (twin-registry, PostgreSQL)
| 필드 | 타입 | 제약 |
|------|------|------|
| twin_id | text | PK, `{type}-{loc}-{seq}` |
| twin_type | enum(patient,device,facility,organ) | not null |
| tenant_id | text | not null, RLS 키 |
| model | text | not null (예 `bed.v1`) — semver |
| relations | jsonb | `[{rel:enum(located_in,assigned_to,connected_to,part_of), target:twin_id}]` |
| current_state | jsonb | 도메인 스키마(§9.3) 검증 |
| data_sources | text[] | — |
| created_at/updated_at | timestamptz | not null |

### 9.2 Canonical Event (Kafka, Avro/JSON Schema)
| 필드 | 타입 | 비고 |
|------|------|------|
| event_id | uuid | 멱등성 키(중복 제거 기준) |
| schema_version | int | 진화 대응 |
| tenant_id | text | not null |
| twin_type / twin_id | enum / text | — |
| source | enum(HIS,PACS,AI,IOT,BIM) | — |
| observation_type | text | 예 `ops.bed_status` |
| payload_ref | text | `s3://...` 또는 inline(`payload` 택1) |
| phi | bool | PHI 분류(§11.1) |
| occurred_at / ingested_at | timestamptz | 지연 측정 |

- 멱등성: `event_id` 기준 컨슈머 측 dedup. 순서: `(twin_id)` 파티션 키로 트윈 단위 순서 보장.

### 9.3 운영 트윈 상태 스키마 (예: bed.v1)
```jsonc
{ "status": "occupied|vacant|cleaning|blocked",
  "patientRef": "Patient/123 | null",
  "since": "ISO-8601",
  "ward": "ward-3F" }
```
> ER/OR/Ward/Flow 각 모델도 동일 방식으로 `*.v1` 스키마 정의(Do 단계 산출).

## 10. 비기능 요구 (NFR)

> 🔧 **right-size 교정 (v0.4)**: 아래 표는 v0.2 엔터프라이즈(K8s/Kafka, 다병원) 가정의 수치다. 실배포는 **단일 VM·단일 병원·폴링(60s)** 이므로 [ADR-001](../ADR-001-separate-twin-service.md) 기준으로 다음과 같이 교정한다:
> - 이벤트 처리량/테넌트 50+/병상 10만+ → **단일 병원 규모**(병상 ~수백, 폴링 인제스트)로 축소. 대규모는 향후 클라우드 이전 시 재적용.
> - 상태 반영 지연 p95 ≤ 5s(Kafka 실시간 전제) → **인제스트 폴링 주기 `INGEST_INTERVAL_SEC`(기본 60s)** 로 대체. (실시간 필요 시 HIS `floor` SSE → Redis 브리지 추가)
> - **이벤트버스**: 설계 "Redis Streams" → 현 구현은 경량 **Redis List(LPUSH/BRPOP) 잡 큐**. 부하 증가 시 Streams 전환.
> - 가용성/RPO/RTO: 단일 VM 한도 내(컨테이너 restart=unless-stopped, 볼륨 백업)로 운영.

| 항목 | 목표값 (v0.2, 클라우드 이전 시 적용) |
|------|--------|
| 이벤트 인제스천 처리량 | ≥ 5,000 events/s (피크), 테넌트당 ≥ 500/s |
| 상태 반영 지연(E2E) | p95 ≤ 5s (HIS 이벤트 → 대시보드) |
| API 응답 | 조회 p95 ≤ 300ms, 시뮬 잡 수락 ≤ 1s |
| What-if 시뮬레이션 | 1주 horizon 단일 시나리오 ≤ 60s |
| 가용성 | 핵심 조회/대시보드 99.9%, 시뮬레이션 99.5% |
| 시계열 보존 | 원본 13개월 hot, 이후 cold 아카이브(의료기록 법정 보존기간 정합 — Q10) |
| 확장성 | 테넌트(병원) 50+ 수평 확장, 병상 트윈 10만+ |
| 복구 | RPO ≤ 5분, RTO ≤ 1시간 |

## 11. 영상 PHI 비식별 & 컴플라이언스 상세

### 11.1 PHI 분류 & 태깅
- 최소수집 원칙: 트윈 운영에 필요한 필드만 수집. 필드 단위 PHI 태그(레지스트리 카탈로그) → `phi:true` 자동 판정.
- 접근: 목적 기반 접근통제(treatment/operations/research), 역할×목적 매트릭스.

### 11.2 영상 비식별 (P0 통합 레이어 책임)
- **DICOM 메타 비식별**: PS3.15 Confidentiality Profile에 따라 환자 식별 태그 제거/치환(가명).
- **픽셀 번인(burned-in) PHI 제거**: 일부 모달리티(초음파·스캔)의 영상 내 텍스트 OCR 검출 후 마스킹. ← **중대 항목, dicomweb-connector 단계에서 수행**.
- 재식별 위험관리: 가명↔원본 매핑은 별도 보안 저장소(키 분리), 접근 감사.
- 비식별 책임 위치: 기본 P0 커넥터에서 수행(PACS 측 미지원 가정) — Q11로 확정.

### 11.3 감사 (IHE ATNA)
- 모든 PHI 접근/비식별/내보내기 이벤트를 **IHE ATNA(RFC 3881 기반) 포맷**으로 기록, WORM 저장.

### 11.4 AI 결과 표준
- 영상 AI 결과 배포는 **IHE AIR 프로파일** + DICOM SR 준수(레퍼런스 §3-2 반영).

## 12. 에러 처리 & 복원력

| 시나리오 | 처리 정책 |
|----------|-----------|
| HIS/PACS 커넥터 장애 | 지수 백오프 재시도 + 서킷 브레이커, 미수신 구간 backfill(타임스탬프 기준) |
| Kafka 유실/중복 | at-least-once + 컨슈머 멱등(event_id dedup), DLQ(Dead Letter Queue) |
| 이벤트 스키마 불일치 | schema_version 라우팅, 미지원 버전 → DLQ + 알림 |
| 시뮬레이션 잡 실패 | 상태 `failed` + 원인코드, 재시도 N회, 부분결과 폐기 |
| AI 추론 타임아웃/실패 | 폴백(예측 없이 통계 기반 진행) + degraded 플래그 |
| 백프레셔 | 컨슈머 lag 임계 초과 시 비핵심 토픽 스로틀, 자동 스케일아웃 |

## 13. 테스트 계획

| 레벨 | 범위 | 전략 |
|------|------|------|
| 단위 | 변환 로직(FHIR→Canonical), 산식(KPI), DES 규칙 | 골든 샘플 기반 |
| 통합 | 커넥터↔외부 | **샌드박스 모킹**: HAPI-FHIR 테스트서버, dcm4chee/Orthanc(DICOMweb), KServe mock |
| 계약 | API 스키마 | OpenAPI 기반 contract test |
| 시뮬 검증 | DES 정확도 | 과거 실적 재현(백테스트) — 예측 vs 실측 오차 허용범위 |
| 비기능 | NFR(§10) | 부하테스트(처리량/지연), 카오스(커넥터 장애 주입) |
| 보안 | PHI/접근 | 비식별 검증(픽셀 번인 잔존 0), RBAC 침투, 감사 누락 0 |
| QA 방식 | 로그 기반 | bkit **Zero Script QA**(구조화 JSON 로그 + 실시간 모니터링) 활용 |

## 14. 규제 ↔ 통제 추적성 (Traceability) & IEC 62304

| 규제 | 핵심 요구 | 설계 통제 |
|------|-----------|-----------|
| 개인정보보호법 | 최소수집·목적제한·동의 | §11.1 PHI 태깅, 목적기반 접근, FHIR Consent(P3) |
| 의료법 | 기록 보존·접근통제 | §10 보존기간, RBAC, ATNA 감사 |
| 보건의료데이터 가이드라인 | 가명·비식별 | §11.2 비식별 파이프라인 |
| 식약처 SaMD / IEC 62304 | SW 생명주기·안전등급 | §14.1 등급 분류 + PDCA 문서화 체계 |
| HIPAA(미) | 암호화·감사·최소권한 | §3.5 암호화, ATNA, RBAC |
| GDPR(EU) | 데이터주체 권리·DPIA | 동의/삭제 처리, DPIA 수행(차기) |

### 14.1 IEC 62304 안전등급
- 본 플랫폼 P1(운영 트윈)은 **임상 의사결정에 직접 개입하지 않는 운영 의사결정 지원** → 예비 **Class A** 추정. 단 환자 안전 영향 분석 후 확정(Q12).
- P3(환자 트윈)·임상 의사결정 지원 기능은 **Class B/C** 가능 → 별도 안전등급 분류와 강화된 생명주기 프로세스 적용.

---

## 6.1 추가 Open Questions (검증 반영)

| # | 항목 | 영향 |
|---|------|------|
| Q9 | KPI 목표값·베이스라인 측정 기간 확정 | KPI 추적 |
| Q10 | 시계열/의료기록 **법정 보존기간** | 저장 비용·아카이빙 |
| Q11 | 영상 PHI 비식별 **책임 위치**(커넥터 vs PACS) | 비식별 설계 |
| Q12 | **IEC 62304 안전등급**(A/B/C) 분류 | 전체 프로세스 강도 |
| Q13 | 이벤트 정합성 수준(at-least-once+멱등 확정) | 데이터 신뢰성 |
| Q14 | TimescaleDB vs InfluxDB, Neo4j 도입 여부 | 저장 아키텍처 |
| Q15 | DES 입력(HIS 과거실적) 품질·결측 처리 | 시뮬 신뢰성 |

---

> 다음: `/pdca do` 로 구현 착수, 또는 `infra-architect`로 K8s/Terraform 상세 설계.
