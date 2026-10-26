# 참고 프로젝트 검토 (Reference Projects)

> 빌드 전 참고할 오픈소스/레퍼런스 평가 — 실제 스택(단일 VM 15GB·GPU없음·Docker Compose·Orthanc 기존·AI 외부 REST) 기준
> 작성일: 2026-06-08

판정 기준: **채택(바로 사용)** / **참고(아키텍처·코드 학습)** / **제외(환경 부적합)**

---

## 1. 디지털 트윈 플랫폼 프레임워크

| 프로젝트 | 내용 | 판정 | 사유 |
|----------|------|------|------|
| **Eclipse Ditto** | IoT 디지털 트윈 코어(트윈을 API로 표현, 트윈 레지스트리). Java + MongoDB | **참고** | 트윈 레지스트리/상태 모델 개념 우수하나 Java+Mongo+메시징으로 **15GB VM엔 무거움**. 개념만 차용 |
| **OpenTwins** | Ditto 기반 + 시뮬레이션 + ML + 3D-IoT-AI 통합. InfluxDB/Grafana 등 | **참고** | "3D+IoT+AI 트윈" 레이어링·FMI/ML 통합 패턴이 우리 목표와 가장 유사. 단 풀스택 채택은 과중 → **아키텍처 청사진으로 학습** |
| 자체 경량 트윈 코어 | Postgres(레지스트리)+Redis Streams(이벤트) | **채택** | 우리 풋프린트 예산에 맞는 현실 선택. Ditto/OpenTwins 개념을 경량 구현 |

> 결론: **플랫폼은 자체 경량 구현**, 단 Ditto의 트윈-모델/레지스트리 설계와 OpenTwins의 3D-IoT-AI 레이어링을 설계 레퍼런스로 삼는다.

## 2. 병원 운영 트윈 / DES (Phase 1 핵심)

| 프로젝트 | 내용 | 판정 |
|----------|------|------|
| **npj Digital Medicine — Health DT + DES (critical care)** | 실시간 상태 기반 DES로 중환자 워크플로 최적화하는 *health digital twin* 프레임워크 논문 | **참고(필독)** — Phase 1의 학술 청사진 |
| **BeatriceBon/Patient-Flow ED DES (SimPy)** | 응급실 환자 흐름 SimPy 모델(대기/큐/가동률) | **참고** — ER 트윈 모델 직접 차용 |
| **hxri/hospital_simulation (SimPy)** | 병원 환경 DES 일반 | **참고** — DES 구조 학습 |
| **misken/obsimpy** | SimPy 환자 흐름 모델 + 튜토리얼 | **참고** — SimPy 입문/패턴 |
| AnyLogic Hospital DT 케이스 | 병원 운영 DT(상용) | **참고(개념만)** — 상용, 채택X |

> 결론: **DES 엔진 = SimPy**(설계대로). 위 repo들의 ED/병상 모델을 베이스라인으로, npj 논문을 실시간 연동 설계 기준으로.

## 3. FHIR / 상호운용

| 프로젝트 | 내용 | 판정 |
|----------|------|------|
| **Medplum** | FHIR-native 플랫폼(Apache2, **Node/TS + Postgres**), HL7/FHIR/통합 엔진 | **참고(조건부 채택)** — 우리 Node 스택과 정합. FHIR 저장/파사드가 필요해지면 1순위 |
| HAPI FHIR | Java FHIR 서버 | **제외** — Java 스택, 무거움 |
| **Orthanc "PACS on FHIR" (Jodogne)** | Orthanc DICOMweb ↔ FHIR ImagingStudy 매핑 | **참고** — 영상↔FHIR 매핑 패턴 |

> 결론: **AI 서버가 이미 FHIR R4를 emit** → 초기엔 FHIR 서버 불필요(직접 소비). 트윈이 FHIR 저장소를 갖게 되면 **Medplum** 검토.

## 4. 의료 영상 AI 파이프라인

| 프로젝트 | 내용 | 판정 |
|----------|------|------|
| **MONAI Deploy — Informatics Gateway** | Orthanc DICOMweb → AI → 결과를 DICOM/HL7/FHIR로 라우팅하는 게이트웨이 | **참고(중요)** — 영상AI 워크플로 라우팅 패턴의 정석. 실행은 GPU 필요라 **패턴만 차용** |
| MONAI Label + 3D Slicer/OHIF | DICOMweb 기반 주석/AI 어시스트 | **참고** — 기존 OHIF와 연계 아이디어 |
| **VolView Insight (Kitware)** | 영상+임상데이터+멀티모달 AI 통합 웹 뷰어 | **참고** — 환자/장기 트윈(P3/P4) 뷰어 후보 |

> 결론: 영상 AI는 **외부 AI 서버**(MedGemma 등)가 담당. MONAI Informatics Gateway의 **Orthanc→AI→결과반영 라우팅 설계**를 ai-orchestrator에 반영. 자체 MONAI 실행은 제외(GPU 없음).

## 5. 3D 시각화 (시설/운영 트윈 뷰)

| 프로젝트 | 내용 | 판정 |
|----------|------|------|
| **xeokit SDK / xeokit-bim-viewer** | 오픈소스 WebGL IFC/BIM 뷰어(브라우저, 대규모 모델, 실시간). "West Riverside Hospital" 예제 보유 | **채택** — 병원 IFC/평면도 3D는 raw Three.js보다 xeokit이 적합 |
| raw Three.js | 범용 3D | **참고** — 트윈 상태 오버레이 커스텀 시 보조 |

> 결론: 시설 3D는 **xeokit** 채택, 상태 오버레이/커스텀 인터랙션은 Three.js 보조.

---

## 5.5 메디컬 디지털 트윈 전용 프로젝트 (P3 환자 / P4 장기)

### 환자 트윈 (Phase 3) — 프레임워크/레퍼런스
| 프로젝트 | 내용 | 판정 |
|----------|------|------|
| **pietrobarbiero/digital-patient (GitHub)** | AI + 수리모델 결합 환자 디지털 트윈 구현(생리 상태 현재/미래 조망) | **참고(코드)** — P3 구현 출발점 |
| **CONNECTED 프레임워크** | IoT/의료기기/스마트폰 실시간 데이터를 공통 도메인 모델로 수집·정규화 + 개인 지식그래프 | **참고** — 데이터 수집/정규화 레이어 설계 |
| **PMDT (Patient Medical Digital Twin, OWL2 온톨로지)** | 생리·심리·행동·유전 정보를 온톨로지로 통합, 시맨틱 상호운용 | **참고** — 트윈 메타모델/온톨로지 |
| **지식그래프 만성질환/당뇨 트윈** | 환자 중심 KG로 추론·예후 | **참고** — graph-svc 도입 시(P3+) |
| **npj Health Systems "Design for a DT in clinical patient care"** | 임상 진료용 환자 트윈 설계 | **참고(필독)** — P3 설계 청사진 |
| HSS Digital Twin Platform(정형외과, $10M/4년) | 정형외과 수술 트윈(기관 프로젝트) | **참고(동향)** |

### 장기/생체 시스템 트윈 (Phase 4, R&D 트랙) — ⚠️ GPU/HPC 필요
| 프로젝트 | 내용 | 판정 |
|----------|------|------|
| **openCARP** | 심장 전기생리 오픈 시뮬레이터(세포→조직→장기→체간 다중스케일, AF 예제) | **참고(P4 핵심)** |
| **MonoAlg3D** | GPU 기반 심장 EP 솔버(스케일러블) | **참고** — GPU 클러스터 전제 |
| **Chaste** | 계산생리/생물 C++ 라이브러리 | **참고** |
| **SimVascular** | 혈류 CFD/심혈관 모델링 | **참고** — 혈류 트윈 |
| **lileitech/Awesome-Cardiac-Digital-Twins** | 심장 트윈 자료 큐레이션 | **참고(인덱스)** |
| Dassault **Living Heart** | 심장 멀티피직스(상용) | **참고(개념)** — 상용 |

> ⚠️ 장기/물리 시뮬은 **GPU/HPC 필수** → 현재 단일 VM(GPU없음)·외부 AI 서버(RTX5080 16GB, 단일)로는 부적합. **P4는 별도 전용 컴퓨트가 생길 때 착수**(R&D 트랙 유지).

### In-silico / 가상환자 (참고 동향, 채택X)
- **Unlearn.AI**: AI 디지털 트윈으로 임상시험 최적화. 신경계 트윈이 **FDA 승인 합성 대조군**(파킨슨/ALS/알츠하이머). Ansys/Siemens Healthineers/Dassault 연계.
- **Dassault Systèmes / Nova In Silico / Certara / Simulations Plus**: 가상환자·in-silico 트라이얼(상용·제약 R&D 중심).
> 우리 범위(진료/운영 트윈)와 목적이 다름 → **방향성 참고만**.

## 6. 종합 권고 (스택 확정안)

| 레이어 | 확정 |
|--------|------|
| 트윈 코어 | 자체 경량(Postgres+Redis Streams) — Ditto/OpenTwins 개념 참고 |
| DES 엔진 | SimPy — ED/병상 오픈소스 모델 베이스라인 |
| FHIR | 초기: AI 서버 FHIR 직접 소비 / 확장: Medplum |
| 영상 AI 라우팅 | MONAI Informatics Gateway 패턴 차용(실행은 외부 AI 서버) |
| 3D 시각화 | xeokit(+Three.js 보조) |
| 대시보드 | Next.js(기존 스택 정합) |

> 다음: 본 권고를 Design(스택 §5)에 반영 후 Phase 1 스캐폴드 착수.

---

## 7. 출처 (Sources)

- [Eclipse Ditto](https://eclipse.dev/ditto/) · [OpenTwins (arXiv)](https://arxiv.org/pdf/2301.05560) · [Distributed DT on OpenTwins (ScienceDirect)](https://www.sciencedirect.com/science/article/pii/S1474034624006219)
- [Top 10 Open Source Digital Twin Platforms (fosspost)](https://fosspost.org/open-source-digital-twin-platforms/)
- [Health DT + DES framework (npj Digital Medicine)](https://www.nature.com/articles/s41746-025-01738-4)
- [BeatriceBon/Patient-Flow ED DES (GitHub)](https://github.com/BeatriceBon/Patient-Flow-Modeling-in-Hospital-Emergency-Departments-with-DES) · [hxri/hospital_simulation](https://github.com/hxri/hospital_simulation) · [misken/obsimpy](https://github.com/misken/obsimpy)
- [AnyLogic Hospital DT 케이스](https://www.anylogic.com/resources/case-studies/hospital-digital-twin-to-improve-operations-and-enhance-patient-experience/)
- [Medplum](https://www.medplum.com/) · [Why Medplum Is Open Source](https://www.medplum.com/open-source) · [Setting a PACS on FHIR (Jodogne, SciTePress)](https://www.scitepress.org/Papers/2024/123846/123846.pdf)
- [Project MONAI (GitHub)](https://github.com/project-monai) · [MONAI Deploy clinical production (NVIDIA)](https://developer.nvidia.com/blog/taking-ai-into-clinical-production-with-monai-deploy/) · [VolView Insight (Kitware)](https://www.kitware.com/volview-insight-a-unified-platform-for-imaging-clinical-data-and-multimodal-ai/)
- [xeokit SDK](https://xeokit.io/) · [xeokit-bim-viewer (GitHub)](https://github.com/xeokit/xeokit-bim-viewer)
- **환자 트윈**: [pietrobarbiero/digital-patient (GitHub)](https://github.com/pietrobarbiero/digital-patient) · [CONNECTED (Frontiers)](https://www.frontiersin.org/journals/digital-health/articles/10.3389/fdgth.2023.1322428/full) · [Semantic Framework for Patient DT (arXiv)](https://arxiv.org/pdf/2510.09134) · [Design for a DT in clinical patient care (npj Health Systems)](https://www.nature.com/articles/s44401-025-00060-1) · [Personalized Diabetes DT KG (PMC)](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC11051158/)
- **장기/심장 트윈**: [openCARP (ScienceDirect)](https://www.sciencedirect.com/science/article/abs/pii/S0169260721002972) · [MonoAlg3D (bioRxiv)](https://www.biorxiv.org/content/10.1101/2025.04.09.647733.full.pdf) · [Awesome-Cardiac-Digital-Twins (GitHub)](https://github.com/lileitech/Awesome-Cardiac-Digital-Twins) · [GPU heart digital twins (PMC)](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC10203142/)
- **In-silico/동향**: [Stanford Medicine — Virtual You](https://medicine.stanford.edu/news/stories/2025/06/medical-digital-twins.html) · [Unlearn.AI](https://www.biology.digital/news/unlearn-ai-launch-2026) · [DT in Personalized Medicine (PMC)](https://pmc.ncbi.nlm.nih.gov/articles/PMC12653454/)
