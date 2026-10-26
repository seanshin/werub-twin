# 오픈소스·신규기능 추가 조사 (2026-06)

> 작성: 2026-06-10 · v1.5+확장 P1 라이브 시점. 차기 P2/P3·Phase4 대비 신규 OSS 평가.
> 선행: [reference-projects](reference-projects.md)(2026-06-08 플랫폼/DES/FHIR/영상) · [reference-medical-twin-survey-2026](reference-medical-twin-survey-2026.md)(Synthea·위험엔진·Pulse·LLM). **본 문서는 그 이후 신규 발견·2026 현황 업데이트 중심**(중복 제외).
> 판정: **채택(바로)** / **시험(PoC 후 결정)** / **참고(패턴만)** / **제외**. 불변식: 단일 VM 15GB·GPU없음·Python3.12·무영향·비PHI.

## 0. TL;DR — 차기 사이클 직접 영향
| 후보 | 용도 | 판정 | 매핑 |
|------|------|:---:|------|
| **Google OR-Tools (CP-SAT)** | 수술실 블록 스케줄·인력 로스터 최적화 | ⭐채택 | P2 X6 확장 / 신규 X6b |
| **Apprise** | 알림 다채널 전송 레이어(80+ 채널, BSD-2, Python) | ⭐채택 | P2 X4 |
| **ntfy** | 자체호스팅 모바일 푸시(작은 Go 바이너리) | 채택 | P2 X4 |
| **Prometheus Alertmanager 시맨틱** | dedup/group/inhibition/quiet-hours 어휘 | 시험 | P2 X4 룰 설계 |
| **fhir.resources** | FHIR 응답 pydantic 타입검증(BSD, S난이도) | ⭐채택 | 무의존·즉시 |
| **vitalscore / sofascore** | NEWS2·qSOFA·SOFA 공인 구현 | 시험 | 임상점수 표준화 |
| **comorbidipy** | Charlson·Elixhauser 동반질환 지수 | 시험(⚠️Py3.13 요구) | 위험엔진 확장 |
| **OHIF Viewer v3 (iframe)** | JPEG 프리뷰 → 실 DICOM 뷰어(MIT) | 채택 | 영상 차원 고도화 |
| **Ciw** | 병동 전동 큐잉 네트워크(blocking) DES | 시험 | P2 X6 전동흐름 |
| **OpenTelemetry FastAPI** | 트레이스(샘플링) | 채택 | 관측성 |
| **Myokit** | CellML 검증 심장 AP 모델(CPU) | 채택 | Phase4 전 0D 고도화 |

## 1. 운영·시뮬·최적화 (P2 직접)

### ⭐ Google OR-Tools (CP-SAT) — 채택
- github.com/google/or-tools · Apache-2.0 · C++/Python wheel · v9.15(2026-01) · pip · **CPU 전용 설계**.
- **수술실 블록 스케줄**(interval var + room별 `NoOverlap` + 집도의/장비 제약)·**인력 로스터**(교대·공정성)에 정확히 매핑. NP-hard지만 중소 병원 규모는 단일 VM에서 충분.
- **매핑**: 현 P2 X6(시뮬 시나리오)에 **수술실 스케줄 최적화**를 OR-Tools로 추가(신규 항목 X6b 제안). 기존 SimPy DES(평가)와 역할 분리 — DES=가동률 평가, CP-SAT=배치 최적화.
- 참고 제약식: j3soon/nurse-scheduling·weiran-aitech/shift_schedule(OR-Tools 간호 로스터, reference-only).

### Ciw — 시험 (병동 전동 흐름)
- github.com/CiwPython/Ciw · MIT · 순수 Python · v3.2.6(2025-06, Py3.8~3.12).
- 개방형 **큐잉 네트워크**: 라우팅 행렬·다중 클래스·**Type-I blocking(하류 만실→상류 차단)**·교착 감지. P2 X6 "병동 전동 흐름"을 SimPy 수작업 대신 선언적으로. 커뮤니티 작음(~170★).
- **매핑**: P2 X6 전동 흐름 모델 PoC. SimPy와 병존(기존 sweep은 유지).

### CPU 예측 라이브러리 (X1 고도화 검토)
- **Nixtla statsforecast**(Apache-2.0, AutoETS/AutoARIMA/MSTL/Theta·conformal): 정확도/노력 최고지만 **의존성에 statsmodels+numba 포함(~150MB+)** — 우리가 의도적으로 피한 statsmodels 재유입. → **시험**(footprint 수용 시) 또는 **MSTL/Theta 수식만 차용**해 현 numpy HW 유지.
- sktime·Darts: 프레임워크 과중 → 제외/참고.
- **현 판단**: P1 numpy HW 유지, 다지표·계절 복합 필요 시 statsforecast 재검토.

### ED 서지 / 환자흐름 모델 (P2 X6 서지 시나리오)
- **STARS/treat-sim**(pythonhealthdatascience, MIT, SimPy, NIHR): 가장 잘 엔지니어링된 오픈 헬스케어 DES — scenario 객체·복제 제어·RAP 구조를 우리 sweep 엔진에 차용. **참고(필독)**.
- **PACER Surge 방법론**(논문, 코드 비공개): MCI 7일 병상가용 Monte-Carlo, 레버=선택수술 취소·역트리아지·미인가 병상. **핵심 발견: ICU 접근이 구속 제약 → 수술 처리량까지 캡** — 우리 서지 모델에 ICU-수술 커플링으로 반영. **참고**.
- HSMA·KHP patient-flow-simulator: 참고.

## 2. 알림·관측성 (P2 X4)

### ⭐ Apprise + ntfy — 채택 (X4 전송 레이어)
- **Apprise**(github.com/caronc/apprise, BSD-2, v1.9.8): 80+ 채널 단일 URL 문법, FastAPI에 직접 import. **전송만** — dedup/escalation/quiet-hours는 우리 X4 룰엔진 책임.
- **ntfy**(Apache-2.0/GPL-2.0, Go 단일 바이너리): 자체호스팅 푸시, 격리 VM에 적합. Apprise가 ntfy 커넥터 보유.
- **매핑**: X4 = (자체 룰엔진: 조건·쿨다운·중복억제·에스컬레이션·quiet-hours) + (Apprise 전송) + (ntfy 푸시). 현 `TWIN_ALERT_WEBHOOK` 단일 채널을 Apprise로 일반화.

### Alertmanager 시맨틱 — 시험(패턴 차용)
- group_by/group_wait/repeat_interval(dedup)·routing tree·**inhibition rules**·silences·mute_time_intervals(quiet hours). X4 룰 스키마 설계 시 이 업계 표준 어휘를 그대로 차용. 사이드카 컨테이너 실행도 가능하나 **패턴 임베드 선호**.
- Keep(keephq): fingerprint dedup 설계 참고. Grafana OnCall: **2026-03 아카이브 → 제외**(의존 시 이전 필요).

### OpenTelemetry FastAPI — 채택(샘플링)
- `opentelemetry-instrumentation-fastapi`(Apache-2.0): `FastAPIInstrumentor.instrument_app(app)` S난이도. 비율 샘플링(~10%)·BatchSpanProcessor 튜닝·경량 백엔드(Tempo/Uptrace 단일). 현 Prometheus 메트릭과 병행.

## 3. FHIR·통합 (무의존·즉시)

### ⭐ fhir.resources — 채택
- github.com/nazrulworld/fhir.resources · BSD · pydantic v2(2025-09). HIS에서 받는 FHIR를 raw dict 대신 타입 검증. FastAPI와 자연 정합. **S난이도 즉시 적용 가능**(파서 점진 교체). ⚠️ v7+는 R4B 서브패키지(R4 wire 데이터엔 무해).

### SQL-on-FHIR 코호트 분석 — 시험
- **sassoftware/sqlonfhir**(Apache-2.0, 순수 Python): ViewDefinition→평탄행→DuckDB/SQLite. 단일 VM에 가벼움 → **먼저 시험**.
- **Pathling**(CSIRO, Apache-2.0): SQL-on-FHIR 정석이나 **JVM+Spark 2~4GB+ 상주** → 배치 전용으로만, 무거우면 sqlonfhir.
- **bulk-data-client**(smart-on-fhir): `$export`로 NDJSON 수집 → **단, HIS가 Bulk `$export` 지원하는지 HIS팀 확인이 게이팅 사실**. (HIS 소액션과 함께 문의 항목)
- HAPI FHIR: 우리 HIS가 이미 FHIR 서버 → 제2 서버 불필요, 참고.

### 임상 점수·위험 (위험엔진 확장)
- **vitalscore**(NEWS2·qSOFA·GCS): 손수 구현 대신 — 단 NHS NEWS2 스펙 대조 후. **시험**.
- **sofascore**(SOFA, MIT): 시험 또는 6장기 룩업이라 hand-roll.
- **comorbidipy**(Charlson·Elixhauser·Frailty, MIT): ⚠️ **Py3.13+ 요구 → 현 3.12와 충돌**. 구버전 핀 또는 격리 필요(검증 선행). **시험**.
- APACHE II/III: 깔끔한 유지보수 패키지 없음 → hand-roll.

### 디바이스 트윈 프레임워크 — 참고(패턴)
- Eclipse Ditto(EPL-2.0): **desired-vs-reported 상태 분리·JSON merge-patch(RFC 7396) 부분 갱신·revision 번호 SSE 이벤트** 패턴 차용 가치(우리 레지스트리에 경량 적용). 풀스택(Java+Mongo)은 과중 → 제외.
- FIWARE Orion-LD: **AGPL-3.0 → 제외**. NGSI-LD 엔티티 모델 명명만 참고.
- W3C WoT TD ↔ DTDL 수렴 중 → 선언적 트윈 타입 스키마는 WoT TD 느슨히 모방, 프레임워크 미도입.

## 4. 영상·시각화

### ⭐ OHIF Viewer v3 (iframe) — 채택
- github.com/OHIF/Viewers · MIT · Orthanc DICOMweb 1급 지원(orthanc-team 페어링 포크 존재). **현 JPEG 프리뷰 → 실 study/multi-frame/MPR/측정**. v3는 컴포넌트 임베드 폐지 → **iframe+postMessage**가 공식 경로. 난이도 S~M(정적 빌드를 리버스 프록시 뒤 배치, StudyInstanceUID URL 전달, Orthanc 인증 패스스루가 주 작업).
- **Cornerstone3D**(MIT, OHIF의 렌더 엔진): 트윈 UI **내부** 임베드(3D 병동 옆 영상 패널) 필요 시 — `next/dynamic ssr:false`, WASM/worker 설정 마찰. 난이도 M~L → **시험**(깊은 임베드 요구 시).

### 3D 인체 에셋 — 채택(라이선스 규율)
- **Z-Anatomy**(CC BY-SA 4.0)·**BodyParts3D**(CC BY-SA 2.1 JP): 환자 아바타용 장기 메시. ⚠️ **share-alike**: 앱 소스엔 전염 안 됨(데이터 에셋)이나 **수정·배포하는 메시 파일은 CC BY-SA로 재공개+출처표기 필수**(DBCLS/Gauthier Kervyn). 서버 렌더/스트림엔 실무상 무리 없음. **배포 전 법무 확인**.
- ThingsBoard(Apache-2.0): 병동/IoT 대시보드 위젯·레이아웃 아이디어 참고(풀스택 Java 미배포).

## 5. CDS / 지식 (CQL)
- cqframework CQL(Java)·Firely CQL SDK(.NET)·openCDS(stale) — **동의/적응 게이트엔 CQL 과잉**. 현 CDS Hooks + Python 술어(또는 `fhirpathpy` 선언적 조건) 유지. HEDIS/CMS 표준 측정을 원문 그대로 실행할 때만 CQL→ELM 오프라인 사전컴파일 후 아티팩트 반입 검토. → **참고/제외(런타임)**.

## 6. 생리·임상 (Phase4 전 0D 고도화)
- **Myokit**(BSD, myokit.org): CellML/SBML 검증 이온 AP 모델(ten Tusscher·O'Hara-Rudy)을 CPU로 — 현 FitzHugh-Nagumo 대체 업그레이드. 마찰: Sundials/CVODES apt 설치(순수 pip 아님). **채택(심장 AP 고도화)**.
- **circulatory_autogen**(Apache-2.0, Auckland): CellML 0D 혈류 네트워크 자동조립+MCMC 파라미터 식별(CPU). 환자별 심혈관 트윈 캘리브. clone/conda(비 PyPI). **시험**.
- Physiome/CellML 저장소: 검증된 0D 모델 소스(전사용). **참고**.
- **Pulse Physiology Engine**: ⚠️ 2026 재확인 — **여전히 공식 PyPI wheel 없음**(PyPI `pulse-engine`은 무관한 별개 패키지·false friend). PyPulse는 CMake 소스빌드 산출 컴파일 모듈. CPU는 가능. **2023 보류 유지** — 소스빌드 수용 시에만 시험.
- PyHealth(MIT, PyTorch 동반): 로더·사전학습 추론만(VM GPU 학습 불가) **시험**. MEDS+MEDS-Tab(Apache-2.0, XGBoost/sklearn 순수 CPU): 종단 위험 모델링 CPU 친화 **시험**. FHIR-PYrate(MIT): FHIR→pandas 글루 **시험**.
- twinify(Apache-2.0, JAX-CPU): 차등프라이버시 합성 환자(ε/δ 보장) — Synthea 보완 **시험**. Synthea: 2025 활동은 GenAI 모듈 저작 보조·실데이터 규칙추출, **공식 한국 모듈팩 없음**(로컬라이즈 DIY).
- Pharmpy/PKPy/PBPK: 단일 신장 PK엔 과잉 → **참고**(실 popPK 필요 시).
- openCARP/SimVascular: GPU/HPC **제외 유지**(B1 대기).

## 7. HIS팀 확인 필요 (조사 산출 후속)
1. HIS FHIR **Bulk `$export`** 지원 여부 → sqlonfhir/Pathling 코호트 분석 경로 게이팅.
2. (기존 HIS 소액션 3건과 함께 전달)

## 8. 권고 — 차기 사이클 반영
- **P2 X4(알림 라우팅)**: Apprise+ntfy 채택, Alertmanager 시맨틱으로 룰 스키마 설계. → 설계 시 본 문서 §2 인용.
- **P2 X6(시뮬 시나리오)**: 수술실 스케줄을 **OR-Tools CP-SAT**로(신규 X6b), 전동흐름은 **Ciw** PoC, 서지는 STARS/PACER 패턴(ICU 구속 커플링).
- **무의존 즉시(사이클 무관)**: fhir.resources 타입검증·OTel 트레이스 — 소규모 PR로 점진 도입 가능.
- **영상 고도화(별도 기능)**: OHIF iframe로 JPEG 프리뷰 대체 — A4 영상 종단(DICOM UID 재링크) 완료 후 가치 극대화.
- **Phase4 전 0D 고도화**: Myokit로 심장 AP 검증모델화(GPU 불요) — Phase4 GPU 확보 전에도 신뢰성 향상 가능.
