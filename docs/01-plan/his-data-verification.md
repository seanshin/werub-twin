# HIS/PACS 데이터 검증 & 기존 트윈 GAP 분석

> 서버 직접 점검 결과 (2026-06-08) — 운영 트윈 데이터 가용성 + 기존 구현과의 격차

> 🔑 **결론**: 디지털 트윈은 **그린필드가 아니다.** HIS(Hospital RUN)에 데이터·시뮬레이터·공간(3D) 백본이 이미 존재한다. 트윈 프로젝트 = 이를 **진짜 디지털 트윈으로 진화·제품화**.

---

## 1. HIS = Hospital RUN (실측)

- NestJS(apps/api) **134모듈 / 1768 API** + Next.js15(apps/web) 241페이지 + Expo 모바일, Prisma/PG16/Redis7.
- API base `http://127.0.0.1:4000`, Swagger `/api/docs`, OpenAPI `/api/docs-json`.
- 표준: **FHIR R4 풀서버** `/fhir/R4/{Patient,Encounter,Condition,Procedure,Location,...}` + **OMOP CDM**.
- AI: `/api/v1/ai/*` → WeRU.B AI 서버 프록시 (`/ai/predict/readmission`, `/ai/fhir/*`, `/ai/auto-soap` 등).
- 응답포맷 `{error:{code,message,details}, meta:{requestId,timestamp}}` (우리 Design 규약과 동일 ✅).

## 2. 운영 트윈 데이터 — 모두 가용 ✅

| 데이터 | 엔드포인트 |
|--------|-----------|
| 병상/병동 | `/api/v1/beds/list|wards|status|available`, `/beds/ward/{id}/occupancy`, `/dashboard/bed-occupancy` |
| 입퇴원/전동 | `/api/v1/admissions/{create,active/list,{id}/discharge,{id}/transfer-bed}`, `/transfer/*` |
| 중환자 | `/api/v1/icu/{beds,patients,dashboard,alerts/news2}` |
| 응급 | `/api/v1/emergency/{triage,queue,stats,analytics}` |
| 수술 | `/api/v1/surgery/{schedule,rooms,{id}/ai-risk}` |
| 운영통계 | `/api/v1/operational-stats/{ward,admission-trends,patient-flow,disease,financial}` |
| 간호 | `/api/v1/nurse-station/{queue,tasks,stats}` |
| 장비(P2) | `/api/v1/equipment/{,stats,inspections-due,maintenance-logs,{id}/status}` |

## 3. PACS = Orthanc (실측) ✅

- DICOMweb `/dicom-web/`(QIDO/WADO/STOW) 활성, WADO `/wado`. nginx 노출(https) + docker net `openpacs_default`(orthanc:8042).
- 인증: Basic `admin:pacs1234!`. 실데이터 **33 studies / 24 patients / 188 instances**.

## 4. 기존 트윈-인접 모듈 (중복 주의) ⚠️

| 모듈 | 현재 구현 | 한계 |
|------|-----------|------|
| `simulator` | 실시간 환자흐름 시뮬(외래/응급/입원 엔티티, patientRate/emergencyRate, lab/imaging prob, zone 이동, speed/inject) | **시각화 데모용** — 실데이터 캘리브레이션·예측 최적화 아님 |
| `metaverse` | `SpaceNode`(층/구역/좌표/capacity/장비) + `PatientLocation`(실시간 위치/trail) + heatmap + structure/stream | **2D 구역 모델** — 진짜 3D/IFC·양방향 트윈 바인딩 아님 |
| `floor` | SSE 실시간 이동 이벤트 스트림 + topology/flows | 채널만, 트윈 상태모델 부재 |
| `operational-stats`/`dashboard` | 운영 분석/대시보드 | 현재 상태 보고 — 예측/시나리오 없음 |

기존 설계문서: `~/hospital-run/docs/01-plan/features/{metaverse-hospital-space, metaverse-patient-journey, hospital-simulator}.plan.md`

## 5. 트윈이 추가할 GAP (차별 가치)

| # | GAP | 설명 |
|---|-----|------|
| G1 | **예측 What-if DES** | 실데이터(도착률·재원분포) 캘리브레이션 → 병상/스케줄/인력 시나리오별 KPI 예측·최적화 |
| G2 | **진짜 3D 트윈** | metaverse 2D → xeokit/IFC 3D + 트윈 상태 양방향 실시간 바인딩 |
| G3 | **멀티 트윈 확장** | 환자(P3: FHIR+AI 예측/영상), 기기(P2: equipment+예지보전), 장기(P4) |
| G4 | **통합 트윈 코어** | 흩어진 bed/floor/metaverse/equipment를 트윈 레지스트리+상태모델로 통합 |
| G5 | **AI 예측의 트윈 반영** | readmission/complication/vision 결과를 트윈 상태·시뮬 입력으로 결합 |

## 6. 아키텍처 재정렬 필요

별도 레포 그린필드 Enterprise 설계(K8s/Kafka/Neo4j)는 폐기. 트윈은 **Hospital RUN 자산(데이터/시뮬/공간/FHIR/AI) 위에 GAP을 얹는 형태**로 재정렬한다. 구현 위치(모노레포 확장 vs 별도 서비스)는 결정 필요 → Plan/Design 갱신 예정.
