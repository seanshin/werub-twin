# 기존 시스템 연동 레퍼런스 (HIS · PACS · AI)

> 메디컬 디지털 트윈 플랫폼 — 기존 자산 연동 설계를 위한 표준/레퍼런스 조사
> 작성일: 2026-06-08
> 관련: [Plan 문서](./medical-digital-twin-platform.md)

본 플랫폼은 HIS·PACS·메디컬 AI를 **새로 만들지 않고 연동**한다. 아래는 각 연동의 표준과 권장 패턴.

---

## 1. HIS 연동 — FHIR REST API (확정)

- **FHIR**는 공통 데이터 모델 + REST 아키텍처로 이기종 의료 시스템 간 데이터 교환을 표준화. 모놀리식 데이터 사일로 → 개방형 API로 전환을 가능케 함.
- HIS뿐 아니라 **LIS(검사), AP(병리), RIS(영상정보)** 까지 동일 표준으로 통합 가능 → 트윈의 단일 환자 뷰 구성에 유리.
- 운영 옵션: 자체 FHIR 서버(예: **HAPI-FHIR**) 또는 매니지드(**Google Cloud Healthcare API** 등)로 정규화 계층 운영.
- 트윈 관점: EHR·의료기기·웨어러블·유전 정보를 FHIR로 모아 **실시간 통합 → 예측 분석**의 토대.

**적용 결정**
- HIS의 FHIR API를 1차 소스로 사용, 어댑터 최소화.
- 실시간성이 필요한 이벤트는 HL7 v2(ADT/ORU) 또는 FHIR Subscription 검토.

---

## 2. PACS 연동 — DICOMweb (RESTful)

- **DICOMweb**: DICOM 표준의 RESTful 웹서비스. 영상 저장·조회·열람을 HTTP로 수행.
  - **QIDO-RS**: 검색(메타데이터 질의)
  - **WADO-RS**: 조회(픽셀/영상 다운로드)
  - **STOW-RS**: 저장(결과/주석 업로드)
- 클라우드 PACS 확산의 핵심 인에이블러 — 온프렘 PACS와 동일 기능 + 확장성·원격 접근.
- **실무 패턴**: "AI 라우터가 **QIDO-RS로 메타데이터**, **WADO-RS로 픽셀 데이터**를 처리 컨테이너로 전달" → 영상 AI 파이프라인의 정석.
- DICOMweb ↔ **FHIR ImagingStudy** 연계로 영상 시스템과 EHR 상호운용 강화.
- 트윈 관점: MRI·CT·PET 고해상 영상 → 환자별 해부/생리 가상모델(환자·장기 트윈) 구성의 입력.

**적용 결정**
- PACS의 DICOMweb 지원 여부 확인(미확인 항목) → 미지원 시 DICOMweb 게이트웨이(예: dcm4chee) 도입.
- 대용량 영상은 별도 전송 경로/캐시로 분리.

---

## 3. 메디컬 AI 연동 — 서빙 + 결과 통합 표준

### 3-1. 모델 서빙 (인프라)
- 규제 도메인(의료)은 **저지연 실시간 추론(임상 의사결정 지원)** 과 **대량 배치 처리**, **HIPAA 등 프라이버시** 를 동시에 충족해야 함.
- 표준 스택: **KServe**(CNCF) + **NVIDIA Triton Inference Server**.
  - KServe: 다중 런타임·멀티모델 서빙(InferenceService + TrainedModel CR), 예측형·생성형 모두 지원.
  - Triton: 다중 프레임워크 고성능 서빙 엔진.
  - 경량 대안: FastAPI(낮은 복잡도 케이스) — Triton과 K8s 상 벤치마크 비교 존재.
- **연합 추론(Federated inference)**: 데이터에 가까운 곳에서 로컬 추론 → 프라이버시 민감 의료에 적합.

### 3-2. AI 결과 통합 (워크플로 표준) ⭐ 중요
- **IHE 프로파일** (방사선 AI 워크플로의 사실상 표준):
  - **AIW-I (AI Workflow for Imaging)**: 영상 획득 → AI 서비스 요청 → 분석 → 결과를 PACS로 분배하는 단계 정의.
  - **AIR (AI Results)**: AI 결과 표현/배포.
- **결과 표현 포맷**:
  - **DICOM SR(Structured Report)** + **DICOM SC(Secondary Capture)**: 영상 뷰어에 주석/측정으로 통합.
  - **HL7 FHIR Observation** + **Common Data Elements(CDE)**: 구조화 리포트/EHR에 텍스트 데이터로 통합.
  - **CDS Hooks**: 임상 의사결정 지원 시점 통합.
- 권장: AI 통합은 **IHE · DICOM · HL7 v2 · FHIR · CDS Hooks** 표준 준수 → 다수 AI 솔루션의 자동 리포트 반영.

**적용 결정**
- AI 서빙 방식(REST/gRPC/모델서버) 확정 필요(미확인 항목) → KServe/Triton 표준 권장.
- 영상 AI 결과: **DICOM SR → PACS 저장(STOW-RS)** + **FHIR Observation → 트윈 상태 반영**의 이중 경로.
- 위험예측/NLP 결과: **FHIR Observation/DocumentReference** 로 트윈 코어에 적재.

---

## 4. 디지털 트윈 플랫폼 아키텍처 레퍼런스

- 구성: **물리 실체(환자/기기/시설) + 가상 모델 + 양방향 실시간 연결**. 스택 = 데이터 파이프라인 + 모델링 + 저장 + 통합 컴포넌트.
- **K8s 오케스트레이션 마이크로서비스**: 디바이스 연결, 실시간 데이터 저장/시각화, ML 기반 실시간 예측 스트림 등 트윈 플랫폼 기본 요구를 커버. 로드밸런싱·스케일링·서비스 디스커버리 자동화.
- 프라이버시·감사: **연합학습 + (선택) 블록체인** 으로 프라이버시 보존·감사 가능 분석 연구 사례.
- 핵심 설계 고려: 멀티티어, 마이크로서비스, 실시간 처리, 분석 인프라, 클라우드 네이티브(컨테이너화·오케스트레이션).
- **최대 난제 = 상호운용성**: 이기종 AI 아키텍처·통신 프로토콜 간 표준 인터페이스/포맷 부재 → 본 플랫폼이 **표준(FHIR/DICOMweb/IHE) 기반 통합 레이어**로 해결.
- 참고 오픈소스: **OpenTwins**(3D-IoT-AI 디지털 트윈 프레임워크).

---

## 5. 출처 (Sources)

**HIS / FHIR**
- [Digital twin for healthcare systems (NCBI PMC)](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC10513171/)
- [HAPI-FHIR Server Implementation for HIS Interoperability (arXiv)](https://arxiv.org/pdf/2402.02838)
- [FHIR | Google Cloud Healthcare API](https://docs.cloud.google.com/healthcare-api/docs/concepts/fhir)
- [The Complete Guide to FHIR in Healthcare (CapMinds)](https://www.capminds.com/blog/the-complete-guide-to-fhir-in-healthcare-architecture-use-cases-and-implementation/)
- [HL7 Integration Services (Chetu)](https://www.chetu.com/healthcare/hl7-integration-services.php)

**PACS / DICOMweb**
- [DICOMweb: The Future of Medical Imaging on the Web (MiNNOVAA)](https://minnovaa.com/dicomweb/)
- [Creating a Medical Imaging Workflow Based on FHIR, DICOMweb, and SVG (PMC)](https://pmc.ncbi.nlm.nih.gov/articles/PMC10287854/)
- [Current progress of digital twin construction using medical imaging (NCBI)](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12370374/)

**AI 서빙 / 결과 통합**
- [Scalable and Secure AI Inference in Healthcare: FastAPI vs Triton on Kubernetes (arXiv)](https://arxiv.org/html/2602.00053v1)
- [MLOps 2026: Why KServe and Triton are Dominating Model Inference (DEV)](https://dev.to/dataformathub/mlops-2026-why-kserve-and-triton-are-dominating-model-inference-577m)
- [KServe Model Serving Frameworks Overview](https://kserve.github.io/website/docs/model-serving/predictive-inference/frameworks/overview)
- [Integrating and Adopting AI in the Radiology Workflow: IHE Profiles Primer (RSNA Radiology)](https://pubs.rsna.org/doi/full/10.1148/radiol.232653)
- [Automated Integration of AI Results into Radiology Reports Using CDEs (PMC)](https://pmc.ncbi.nlm.nih.gov/articles/PMC12572421/)
- [Imaging AI in Practice: Future Workflow Using Integration Standards (RSNA AI)](https://pubs.rsna.org/doi/full/10.1148/ryai.2021210152)

**디지털 트윈 아키텍처**
- [Digital twin for personalized medicine development (Frontiers)](https://www.frontiersin.org/journals/digital-health/articles/10.3389/fdgth.2025.1583466/full)
- [A Technological Review of Digital Twins and AI for Predictive Healthcare (PMC)](https://pmc.ncbi.nlm.nih.gov/articles/PMC12294331/)
- [Federated microservices architecture with blockchain for healthcare analytics (Nature)](https://www.nature.com/articles/s41598-026-39837-1)
- [OpenTwins: open-source 3D-IoT-AI digital twin framework (arXiv)](https://arxiv.org/pdf/2301.05560)
