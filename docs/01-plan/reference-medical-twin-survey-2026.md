# 메디컬 디지털 트윈 보강 레퍼런스 조사 (2026)

> 목적: [Phase 5 가상환자 아바타 기획서](features/virtual-patient-avatar-phase5.plan.md) 보강 — 사용자 제공 보고서(Pulse/MedGemma/PatientSim/rohySimulator) 외 추가 프로젝트·방법론 조사.
> 조사일: 2026-06-09 (웹 조사).

## 0. 핵심 발견 (TL;DR)
1. ⭐ **Synthea(MITRE)** — 종단(longitudinal) 합성 환자 FHIR 생성기. **우리의 "과거 시계열 부재" 문제를 개발·검증 단계에서 직접 해결**(수개월~수년 추세 데이터 합성).
2. ⭐ **UKPDS Risk Engine/Outcomes Model 2** — 검증된 당뇨 합병증 위험(P5-1 채택 모델 확정). 엔진은 라이선스, **방정식(UKPDS 56/82)은 논문 공개** → 계수 구현 가능.
3. **가상환자 LLM 패턴**(AIPatient=RAG+멀티에이전트, AgentClinic, MedAgentBench) — P5-2/P5-5 설계 패턴(RAG·다중에이전트·EHR 벤치).
4. **장기 시뮬 생태계**(openCARP·Cardioid·simcardems·Chaste·biv-me·ECGSIM) — Phase 4 GPU 트랙 구체화.
5. ⭐ **의료진 개인 지식 RAG** — **PaperQA2**(인용 RAG) 표준 + **AI서버 RAG 내장**(`/api/rag/*`·`/api/medical/reference`·bge-m3) → **무의존** 구현 가능(§5.1).

## 1. 합성·종단 데이터 (시계열 격차 해결) ⭐
| 프로젝트 | 내용 | 우리 적용 |
|------|------|------|
| **Synthea / SyntheticMass** (MITRE, Apache-2.0) | 모듈식 질병모델로 **종단 합성 환자**(출생~사망 이력) FHIR R4/CCDA/OMOP 생성. 100만+ 레코드 공개. | 당뇨 종단 코호트 합성 → **P5-1 시계열·질병진행 개발·검증**, 실데이터 확보 전 안전 샌드박스(비PHI) |

→ 실데이터(스냅샷)만으로 막혔던 시계열을 **합성 종단 데이터로 개발·검증** 후, 실데이터 누적 시 교체. PHI 없는 합성이라 규제 부담도 없음.

## 2. 검증 위험엔진 (P5-1)
| 모델 | 대상 | 가용성 |
|------|------|------|
| **UKPDS Risk Engine v3 / Outcomes Model 2** (Oxford DTU) | T2DM 관상동맥·뇌졸중·신부전·미세혈관 | 엔진 라이선스, **방정식 논문 공개**(UKPDS 56/82) → 계수 구현 |
| **ASCVD Pooled Cohort Equations** (ACC/AHA) | 10년 동맥경화성 심혈관 | 공개 계수 |
| **CKD-EPI / KDIGO** | eGFR→CKD 단계 | 공개 공식 |

→ P5-1을 "막연한 위험식"이 아닌 **공인 모델 계수 구현 + 논문 케이스 백테스트**로. (UKPDS는 NICE 표준 모델)

## 3. 전신 생리 엔진 (P5-3)
| 프로젝트 | 내용 |
|------|------|
| **Pulse Physiology Engine** (Kitware, CPU) | 심박·혈압·호흡·혈당·약물대사 실시간 수치 스트림(사용자 보고서) |
| **BioGears** (Pulse 전신) | Pulse의 전신, DoD 자금 |

## 4. 장기/심장 시뮬 생태계 (Phase 4 GPU)
출처: *Awesome-Cardiac-Digital-Twins* 카탈로그.
| 영역 | 도구 |
|------|------|
| 전기생리 | **openCARP**, **Cardioid**(torso-ECG), **fenicsx-beat**, **MonoAlg3D**(GPU) |
| 역학/전기-역학 | **simcardems**(FEniCS), **Ambit**, **Alya**, **life^x** |
| 영상→메시 | **biv-me**(CMR→양심실), **UKB atlas**, **cardiac-geometriesx** |
| ECG/신호 | **ECGSIM**, Eikonal ECG, **NeuroKit**(생체신호) |
| 범용 생물물리 | **Chaste**(C++) |

→ Phase 4 PoC를 openCARP(EP)+biv-me(영상→메시)+NeuroKit(ECG) 파이프라인으로 구체화.

## 5. 가상환자 LLM (P5-2 / P5-5)
| 프로젝트/연구 | 시사점 |
|------|------|
| **AIPatient** (Comms Med 2025) | **RAG + 6개 태스크별 에이전트**로 EHR 기반 가상환자 — P5-2 아바타 설계 패턴 |
| **AgentClinic** (멀티모달, 9과·7언어) | 순차적 임상 의사결정 벤치(정적 QA 한계 지적). Claude-3.5 우수. P5-5 평가 |
| **MedAgentBench** (NEJM AI) | **FHIR 가상 EHR 환경**서 의료 LLM 에이전트 벤치 — 우리 FHIR 연동과 직결 |
| **LLM 가상환자**(JMIR 2025, 문진 챗봇 PMC12180958) | 저비용·확장형 환자대화·피드백 — P5-2 UI |

→ P5-2를 단순 챗이 아닌 **RAG(환자 컨텍스트 검색)+역할 분리** 구조로, 평가는 AgentClinic/MedAgentBench 방식.

## 5.1 의료진 개인 지식 RAG (Clinician Knowledge Twin) ⭐
의료진이 **각자 자신의 논문·가이드라인·진료자료**를 색인해 근거 기반 질의하는 개인 지식베이스.
| 프로젝트/자료 | 내용 | 우리 적용 |
|------|------|------|
| ⭐ **PaperQA2** (Future-House, OSS) | PDF/논문 고정확 RAG, **인-텍스트 인용**, 에이전트형 반복질의, 로컬 저장소, 메타데이터 임베딩+RCS(재랭킹·요약) | 의료진 논문 RAG의 **설계 표준**(인용·정확도) |
| **DoctorRAG** (arXiv 2505) | 지식+환자 유사사례 융합 RAG | 환자 컨텍스트 융합(P5-2 연계) |
| **MKRAG / GraphRAG-의료** | 의학지식 검색증강 QA·그래프RAG | 지식그래프 확장(향후) |
| **OpenEvidence**(상용) | PubMed+FDA 라벨 RAG 임상질의 | 외부지식 융합 벤치마크 |
| **RAG-in-Healthcare 리뷰**(MDPI 2025) | 임상 RAG 모범사례·환각감소 | 검증·가드레일 |

> **결정(2026-06-09)**: PaperQA2 격리 검증 완료(설치가능·import OK·317MB·litellm→AI서버 연동 가능)하나, **AI서버 RAG(`/knowledge` 업로드+per-user 격리+근거)와 중복**이라 **프로덕션 미투입·AI서버 RAG 유지**. PDF 인용 합성이 꼭 필요하면 향후 별도 통합.

**★ 무의존 가능**: AI서버(WeRU.B)에 RAG 내장 — `/api/rag/index`(스마트 청킹)·`/api/rag/search`(벡터, 인접청크 병합)·`/api/rag/ask`·`/api/rag/document/{id}`·`/api/rag/stats` + **의학** `/api/medical/reference`(RAG 벡터검색)·`/api/medical/knowledge/*`(CRUD) + 임베딩 **bge-m3(1024, 의학 다국어)**. → 트윈은 **의료진별 네임스페이스·업로드·접근제어·감사**만 담당, 색인/검색은 AI서버.

## 6. 방법론·프레임워크
| 자료 | 시사점 |
|------|------|
| **Modular computational framework for medical digital twins** (PMC8157963) | 분산 다중스케일 모델 빌드·캘리브·검증 — ADR-001 분리형과 정합 |
| **JMIR 2025 Viewpoint**: "DT는 역학데이터+수학모델 필요" | 데이터·검증 없는 트윈 경계 — 우리 검증전략 강화 근거 |
| **Data-Centric Viewpoint**(PMC11793832), **CKD 시계열 임베딩**(arXiv) | 데이터 중심·종단 임베딩 — 향후 종단 누적 시 적용 |

## 7. Phase 5 보강 제언 (우선순위)
1. **P5-1에 Synthea 도입** — 종단 합성 당뇨 코호트로 시계열·진행 모델 **개발/검증**(실데이터 스냅샷 한계 우회). 비PHI.
2. **P5-1 위험엔진 = UKPDS OM2 + ASCVD + CKD-EPI** 공개계수 구현 + 논문 케이스 백테스트.
3. **P5-2 = RAG + 역할분리(AIPatient 패턴)**, 평가는 MedAgentBench(FHIR) 방식.
4. **Phase 4** = openCARP+biv-me+NeuroKit로 파이프라인 구체화(GPU 확보 후).

## 출처
- Synthea: https://synthetichealth.github.io/synthea/ · JAMIA https://academic.oup.com/jamia/article/25/3/230/4098271 · OMOP https://registry.opendata.aws/synthea-omop/
- UKPDS: https://www.rdm.ox.ac.uk/about/our-clinical-facilities-and-units/DTU/software/risk-engine · UKPDS56 https://pubmed.ncbi.nlm.nih.gov/11724655/ · OM2 https://pmc.ncbi.nlm.nih.gov/articles/PMC8881217/
- Awesome-Cardiac-Digital-Twins: https://github.com/lileitech/Awesome-Cardiac-Digital-Twins · openCARP https://dl.acm.org/doi/10.1016/j.cmpb.2021.106223 · MonoAlg3D https://www.biorxiv.org/content/10.1101/2025.04.09.647733
- 가상환자 LLM: AIPatient https://www.nature.com/articles/s43856-025-01283-x · AgentClinic https://arxiv.org/pdf/2405.07960 · MedAgentBench https://ai.nejm.org/doi/full/10.1056/AIdbp2500144 · JMIR https://www.jmir.org/2025/1/e68486 · 문진챗봇 https://pmc.ncbi.nlm.nih.gov/articles/PMC12180958/
- 프레임워크: 모듈식 DT https://pmc.ncbi.nlm.nih.gov/articles/PMC8157963/ · JMIR Viewpoint https://www.jmir.org/2025/1/e72411 · Data-Centric https://www.ncbi.nlm.nih.gov/pmc/articles/PMC11793832/
- Pulse: https://github.com/kitware/pulse-engine
- 의료진 RAG: PaperQA2 https://github.com/Future-House/paper-qa · DoctorRAG https://arxiv.org/pdf/2505.19538 · MKRAG https://pmc.ncbi.nlm.nih.gov/articles/PMC12099378/ · RAG-Healthcare 리뷰 https://www.mdpi.com/2673-2688/6/9/226 · 간 GraphRAG https://pmc.ncbi.nlm.nih.gov/articles/PMC12748213/
