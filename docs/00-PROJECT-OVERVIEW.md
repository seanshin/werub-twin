# 메디컬 디지털 트윈 — 프로젝트 종합 개요 (Overview / Handoff)

> 🔬 기술 기반(이론·논문·오픈소스·구조) 소개: [00-TECH-FOUNDATIONS.md](00-TECH-FOUNDATIONS.md)

> 최종 갱신: 2026-09-03 (**v1.20.88** — **🚑FHIR 정본 전환 인시던트 아크**[v1.20.87~88]: 실사용 브라우저 검증 중 위험카드 전면 오류 발견 → 원인=**HIS 역할 게이트(8-27)가 레거시 서비스계정 Bearer의 /fhir/R4/*를 전 환자 403**(= 일주일간 조용히 잠복·health/deps는 프록시 기반이라 미탐지). HIS 교차 확인=의도된 정책·**외부 시스템 FHIR 정본은 SMART Backend Services**(SmartAccessLog 감사 모델). 대응: ①`_fhir_get` 폴백/세션 SMART 우선/양방향 복귀(v1.20.87) ②상세 검토 보완(v1.20.88) — SMART 허용목록 밖 3종(**MedicationRequest·AllergyIntolerance·Encounter** — HIS 확장 요청 발신)이 overview/clinical/SBAR/아바타를 전면 502로 만들던 것을 best-effort 부분 열화(fetchErrors·None≠0)로, 폴백 3상태화(denied≠불능·스래싱 방지·거부 TTL 300s). 라이브 실측: risk-cards 10섹션 정상·번들 HIS **7콜·453ms**(P1b 기준 동일=성능 무회귀). ★교훈: 상대 인가 변경은 조용히 죽는다(v1.20.70 동형) — 종단 실사용 스모크가 유일한 탐지였다·핫픽스는 사후 정밀 검토 필수. — 이전 **v1.20.86** — **정밀 리뷰·5차 확장 결선 아크**[v1.20.81~86]: ①**위험엔진 정밀 리뷰 확정 결함 10건 수정**(8각 분석·전건 검증 통과 — afib **HAS-BLED 자동인자 상시 유실**[엔드포인트 함수 직접 호출 시 FastAPI Query 센티널이 override로 유입·bare except 삼킴]·what-if 델타 오염[inputs 에코 불완전]·eGFR 침묵 남성 폴백·PCE 음수 정의역 500·Child-Pugh 미인식 등급 무언 강등·PREVENT 30년식 60+ 외삽 거부[유효 30–59세]·UKPDS 유병기간 항 신설·**임신 적응 게이트 결선**[가임연령 여성 문제목록 감지→CVD 모델군 미산출+사유]·trend 24h 윈도 정합·CDS "None%" 발송 차단) + **병행 전체 델타 감사**(v1.20.69→80·치명 0 — smart.ts id_token **iss/aud/exp 클레임 부재 거부** 하드닝·카탈로그 체커 단어경계·SMART 보조 소싱 실패 500→빈 Bundle 강등) ②**PREVENT base+UACR·full 모델 결선**(#8 계수 게이트 해제 — "supplement 미전사" 보류 계수가 실은 오픈소스 공개[PooledCohort xlsx·CRAN preventr MIT]·프로그램 추출·**Khan S12 worked example 10/10 정확 재현**[SDI 결측=한국 상시 경로 포함]·#8 사전배선 ACR 자동 전달) ③**신규 임상 도메인 2종**: 소화기 출혈 **Glasgow-Blatchford**(0–1점 외래 가능[Stanley BMJ 2017/NICE]·BUN→urea 환산·**Hb 오염 방지**[HbA1c·MCH 배제]) · 급성 췌장염 **BISAP**(SIRS 4기준 자동판정·의식=HIS GCS/ACVPU 소싱·WBC 오염 방지[요 에스터라제 배제]) — 위험카드 번들 8→**10종**·신체지도 소화기 존·스펙 §8·논문집 08/09 ④**정리 트랙**(무회귀 — 계산기 5종 클램프/단위상수 통일 `risk/_util.py`·데드코드 제거·trajectory 핫패스 3컬럼 select) ⑤**MELD 3.0=기구현 확인**(모듈 헤더 stale이 5차 검색의 신규 오인 원인 — 문서 정정). **894 passed**(+27)·vitest 80. **★교훈**: 계수 게이트 보류는 주기적으로 오픈소스 재확인(SCORE2-AP 패턴 반복 재현) · 모듈 헤더 주석도 stale일 수 있다(함수 수준 코드 grep이 정본) · 엔드포인트 함수 내부 호출은 명시 None 전달. — 이전 **v1.20.79** — **성능·UX 강화 아크 + 신규 임상 확장**[v1.20.73~79]: ①**PE 중증도 도메인 신설**(PESI·sPESI·**2026 AHA/ACC 급성 PE 임상분류 Category A–E**[첫 미국 통합 가이드라인·massive/submassive 폐기] — Wells[진단 사전확률]→중증도→처분 경로 완결·`/pe-severity`) ②**모델 카탈로그**([model-catalog](02-design/model-catalog.md)) — 전 모델·점수·엔진·AI경로의 백서/명세/원출처 링크 인덱스 + **CI 등재 강제**(`twin/risk|sim/*.py` 미등재 시 red = 신규 모델의 문서 동반 갱신 강제) ③**근거 토글 전면 세밀화**(카드 ⓘ에 변수·가점 행, 등급/사망률·CI 밴드, 적용/한계, **주요 논문 완전 인용+클릭 링크**[검증 직링크 또는 PubMed만·추측 URL 금지 테스트 강제]) ④**성능·UX 트랙 완주**([기획서](01-plan/features/perf-ux-enhancement.plan.md)·측정 우선): **P0 계측 신설**(`twin/telemetry.py` — 라우트 템플릿별 p50/p95·**요청당 HIS 호출수**→`/metrics`·PHI는 템플릿 라벨만) → 실측으로 차트 1회=**HIS 39콜** 확정 → **P1b 번들+요청스코프 메모**(`request_memo`·`/risk-cards`) A/B 채택(위험탭 30→**7콜**·차트 39→16콜·지연 동급) · **탭 keep-mounted**(재방문 refetch 0) · **U1 임상 입력 UI**(8개 위험카드 전부 — 백엔드 오버라이드를 화면 폼으로·"이번 조회에만 적용·미저장") · 실패 카드 가시화·동의 일괄 배너·번들 분리 ⑤**잔여 완결성 종결**(SBOM `fhir_core` 실제 누락 등재[19→20]·오염 방지 경계 테스트·매뉴얼 정합·**Cerno 회신 전달 CLOSED**) — **867 passed**·vitest 79·prod 라이브. **★교훈**: 안전 게이트 SOUP의 전이 의존은 직접 핀(v1.20.72) · "충분 판정"도 계측 앞에서 재검토(D3 역전) · 통합의 목적이 지연이냐 총량이냐에 따라 A/B 결과가 갈린다. — 이전 **v1.20.68** — **보안 하드닝 아크**[v1.20.65~68]: A3 미인증 원격 PHI 차단(웹 pathGuard·depth-defense)·Redis 인증(`requirepass`)·**신원헤더 HMAC 서명**(검증 없는 `X-Twin-User/Role` 위조 admin 차단·프록시 서명→백엔드 검증·실패 시 scope 스트립·prod `TWIN_IDENTITY_ENFORCE=true` 활성)·**MCP 응답 비식별**(`mcp_deidentify` 기본 ON·FHIR 직접식별자 마스킹·admin이 off 시 `meta.deidentified=false` 감사) + 결함 3건(writeback 403 오분류·스테이징 서명키 폴백·알림 무인가). **S5 약물 groundedness V&V PASS**: DUR 정본 정답셋 25건으로 **동일셋 raw chat 환각 3건 vs 트윈 정본경로(`dur_check` DUR미러·LLM무사용) 환각 0건 대조 = S10-2② 합격근거**(R1 실증)·외부 LLM 모델 원장 SOUP-L1~L3 §12(med42 8B·meditron 7B·qwen2.5:7b·1차소스 verbatim). — 이전 **식약처 LLM 가이드라인 대응 아크 완주**[안내서-1511-01·2026-06-30·트윈=유형② 상용 LLM 어플리케이션]: ①**실 결함 4건 발견·수정**(전부 배포 후 E2E 검증에서 포착) — 출처 없는 LLM 텍스트의 "근거" 표시[v1.20.46·[표7-1]] · temperature=0 언어붕괴로 임상정보 유실[v1.20.52·결정성 수단은 seed] · `cite()`가 관련성 신호 폐기[v1.20.55~60·오인용] · **14b 비결정성**[v1.20.62→63 롤백→64 원인규명: **KV/프리픽스 캐시 콜드/웜**·표본 부족 아님·warmup 1회로 해소] ②**규제 산출물**: FMEA **LLM 위해 7종 F20~F26**[조치 필요 F23 RPN48·F24 RPN32] / V&V **S10 [표6] 성능검증 3종 전건 PASS**[재현성 N=10·수치충실·groundedness] / PCCP **§1.1 [표8] 변경 L1~L6**[선결조건 3.5/4] / **식약처 질의서 초안**[해당여부·유형판정] ③**검증 자동화**: V&V 하니스 5종[`scripts/vnv_s10_*`·정답셋·모델 비교] + **규제문서 stale CI 게이트**[코드=SSOT·자기검증] ④**AI 서버 협의 종결**[R1~R5·Q1~Q4·S1~S6 전건 사인오프] — 서버측 결함 2건 규명·수정[`relevance`=RRF 순위점수라 유사도 정보 부재 → `confidence` 신설(0.49) → **무관 근거 완전 차단**] ⑤**AI 서킷브레이커**[INV-AVAIL-01 P5 해소]. **842 passed**·prod 라이브 검증. **구조적 강점**: LLM 출력의 의무기록 미도달 + 정량 임상산출[위험점수 24종]의 LLM 비경유. 이전 v1.20.44 아키텍처 불변식 감사+PHI 하드닝[BLOCKER 0·전체 PASS·759 passed]. 이전 v1.20.39~41 완결성[MELD 3.0 인벤토리 C3·위험카드 메시지 공통 컴포넌트 D2]·v1.20.38 임상 논문집) · 이전 (**v1.20.27** — 위험평가 UX: 신체지도 존 앵커 내비[9개 위험 도메인의 선형 카드 스택 → 6존 그룹핑+고정 앵커 내비·Human Odyssey UX 분석·정보설계 이식·웹 전용·백엔드 무변경, 기획 `body-map-risk-navigation.plan` Phase 1] · v1.20.24~26 SMART FHIR 활성화·E2E·계약 고정 · #2 CT 볼륨 정합 해소[P2026-0008 실 133슬라이스·volume_sanity ok·AI R3 언락]) · 이전 (**v1.20.23** — SMART FHIR 활성화: HIS SmartClient 발급(블로커 해소)·credential 주입 활성화 + **중심정맥관 소비**(#447·HAI 감시·Caprini 2점) + 수술시간 파생 확인. HIS 계산 Child-Pugh/MELD authoritative·GCS/ACVPU→착란·Procedure→수술. 간성뇌증 등급=HIS 미보유 정정(Child-Pugh 권위 소비로 우회), 737 passed·vitest 32) · 이전 v1.20.22 — SMART FHIR 사전배선(#9~12) · v1.20.21 — 임상 입력 소싱(HIS 게이트·Condition 자동감지) · v1.20.20 — VTE 도메인 완결(Caprini) · 이전 v1.20.19 — Wells DVT + Child-Pugh · v1.20.15~18 — 간질환(FIB-4·APRI·MELD-Na·Child-Pugh)·폐렴(CURB-65)·PE(Wells) · v1.20.12~14 — 품질 하드닝: 분석물질 오염 클래스 스윕(`_name_matches`/`_serum_cr_obs`) · v1.20.11 — 입원 위험 점수 확장(Padua·KDIGO AKI·AWOL) · 공개: **https://twin.example.org** (대시보드 / `/3d` 3D 뷰 / `/manual` 사용 매뉴얼)
> 단일 VM(198.51.100.73)에 기존 HIS/PACS/AI와 **완전 격리** 배포, 실데이터 라이브.
> v1.20.0: **MCP-FHIR 질의 서버** — 트윈 기존 읽기 표면(위험투영·NEWS2·개요·코호트·FHIR read/search)을 표준 **Model Context Protocol 도구**로 노출(`/mcp`·`mcp==1.28.1` FastMCP streamable-HTTP·`mcp_enabled` off 기본 무회귀)해 외부 임상 LLM 에이전트가 트윈/HIS를 대화형 질의. 새 지능 아님 — 기존 서비스 함수를 직접 호출하는 in-process 어댑터. **읽기 6도구**(당시 v1.20.0; **현재 v1.20.1~3에서 읽기 12+writeback 3=15종**으로 확장·[mcp-integration](mcp-integration.md))·**다층 신뢰경계**(전송 api-key→PHI 도구 admin `X-Twin-Role`→자유텍스트 PHI 가드→PHI 미저장→응답 직접식별자 비식별 `mcp_deidentify`→DNS 리바인딩 보호)·전건 감사(`endpoint=mcp:*`)·SOUP-19(전이 의존 CVE 클린). 백엔드 **634 passed**(+15)·실앱 E2E 스모크. 잔여: 프로덕션 배포·신뢰경계 사인오프.
> v1.19.0: **Pulse 생리엔진 통합** — 비동기 예후 What-if(`/kpi/pulse-forecast`·관리자·`pulse` 프로파일/flag off 기본)로 **NEWS2 반응형→예측형 조기경보**(출혈/수액소생/폐렴 시나리오, prod E2E NEWS2 0→5 ~10분 선행). 공식 `kitware/pulse` 이미지 마이크로서비스(127.0.0.1·twin-net)·SOUP-18·trivy 스캔(CRIT 36→13)·CI 스캔 잡. **HIS 게이트 4건 결선**(PR#88): #7 흡연→CVD엔진·#5 기기 사용강도→PdM·#8 ACR/KDIGO CKD 위험범주(PREVENT UACR 위험은 계수 게이트)·#2 CT studyUID↔Orthanc 정합 sanity(P2026-0008류 조기검출). 웹 UX 노출(KDIGO 카드·흡연 정확화·기기 사용강도·Pulse 예후 패널). 백엔드 **619 passed**·웹 Vitest 30.
> v1.18.1: **성능 트랙** — 차트 번들 −54%·`/kpi/cohort` 115배·`/metrics` 127배(집계 캐시)·부하테스트가 숨은 병목 발견·해소. 574 passed.
> v1.18.0: **의무기록형(POMR) UX 전면 개편** — 라이트 임상 테마·디자인 시스템(출처 시각언어)·환자 차트 12탭(`/patient/[id]/chart`)·**시계열 플로우시트**(활력·검사 `/labs`)·임상 설명자료(KDIGO/NEWS2/ASCVD/DUR)·우측 인사이트 레일·SOAP write-back(`/writeback/soap`)·영상 썸네일·운영 콘솔 `/ops` · "AI"→WeRU.B 통일 · **프론트 테스트 하니스(Vitest 22)+CI 통합** · SCORE2-AP 검증자료 전사(fail-safe). 백엔드 **570 passed**. 백엔드 API 불변·스트랭글러 컷오버.
> v1.17.1: **W.Channel 서명 알림 발신** — 트윈 위험 알림을 W.Channel(슬랙 호환)로 push, HIS 6종 웹훅과 동일 검증(`X-HIS-Signature`·비PHI 집계·에스컬레이션). 429 passed.
> v1.17.0: **집단 트윈**(`/kpi/cohort` 병동 위험분포)·**치료 중재 What-if**(금연/강압/혈당/스타틴·다모델 델타)·**예후 백테스트 하니스**·**드리프트 알림 폐루프**·**규제심화**(IEC62366·CEP) + **MedGemma 1.5 멀티모달 라이브**(심장 CT E2E 검증) + 커버리지 70→77%(421 passed). 무의존 확장 A군 소진.
> v1.16.0: NEWS2 조기경보·SCORE2-AP 스캐폴드·PCCP·AI 제안. 344 passed.
> v1.15.1: 4-에이전트 전수검토 보완(위험엔진 안전가드·보안 하드닝·writeback 다모델·웹 fail-safe). 327 passed.
> v1.15.0: **(1) K-CVD 한국 ASCVD 위험엔진 라이브** — 저널 Supplementary worked example 직접취득(2일 게이트 돌파)·계수전사·검증(남2.51%·여1.48% 참조벡터 재현)·preferred=K-CVD, PCE 한국인 1.9배 과대예측 해소. **(2) 규제준비 문서 트랙**(무의존, `docs/05-regulatory/`) — SBOM(CycloneDX)·SOUP 요구명세·V&V 프로토콜·FMEA(IEC 62304/ISO 14971). 위험엔진 다모델 한국 현지화 완성(PCE·PREVENT·K-CVD·UKPDS). 313 passed. 상세 [changelog](04-report/changelog.md).
> v1.14.0: 위험엔진 현대화(AHA PREVENT)+아바타 R1+R2+R3 완성(R3 심장 EP·다장기 메시)·거버넌스·드리프트·규제준비. v1.11.0: 아바타 C단계. v1.9.0: AI 의료 API 4종.

## 1. 한 줄 요약
기존 **HIS(Hospital RUN)·PACS(Orthanc)·메디컬 AI(WeRU.B)** 를 소비하여, 병원 운영·기기·환자를 실시간 트윈으로 모델링하고 **예측·최적화·알림·3D 시각화**를 제공하는 분리형 디지털 트윈 서비스.

## 2. 아키텍처 (정본: [ADR-001](02-design/ADR-001-separate-twin-service.md))
- **분리형 별도 서비스**(Python/FastAPI+SimPy+자체 DB) — 모노레포 아님. 기존 시스템은 **읽기 소비**만, write 없음.
- **단일 VM Docker Compose**: `twin-api`(8200)·`twin-worker`·`twin-postgres`·`twin-redis`·`twin-web`(3500). 기존 34컨테이너 무영향.
- 인증(Bearer/X-API-Key), Alembic 마이그레이션, Prometheus `/metrics`.

```
HIS(FHIR R4·REST) · PACS(DICOMweb) · WeRU.B AI(예측/영상/FHIR)
         └────── 읽기 소비 ──────┐
   [트윈 서비스] twin-api/worker → twin-postgres(비PHI 파생) → 대시보드/3D
                                 └ Redis Streams 잡 큐
```

## 3. 트윈 도메인 (4중 3 라이브)
| Phase | 트윈 | 상태 | 핵심 |
|------|------|------|------|
| 1 | **운영**(병상+ICU+ER+OR) | ✅ 라이브 | 점유·회전·ICU점유·ER부하·OR가동, 예측 DES, 인력/병상 최적화 |
| 2 | **기기** | ✅ 라이브 | PdM 위험·점검준수(equipment 12) |
| 3 | **환자** | ✅ 라이브 | 하이브리드 PHI·AI 재입원/합병증 위험(5) |
| 4 | **장기/생체** | ⏸️ R&D | openCARP/SimVascular — **GPU/HPC 선행** ([Plan](01-plan/features/organ-twin-phase4.plan.md)) |

## 4. 기능 매트릭스
- **트윈**: facility 37 · icu_bed 8 · or_room 5 · device 12 · patient 5 · ops-summary 1 (68)
- **KPI**: bed_occupancy·turnover·avg_stay·patient_flow · icu_occupancy·er_wait·er_load·or_utilization · device(risk/compliance/status) · patient risk_board
- **예측/최적화**: What-if DES(병상증설·ER인력), **ER 인력 최적화 스윕**(SLA 최소인력), **병상 증설 스윕**
- **알림**: 기기 점검초과·환자 고위험·병상 가용부족·**ICU NEWS2 고위험·ER LEVEL_1** (대시보드 배너+워커 로그+webhook)
- **3D**: 병동/ICU/OR 층·병상/기기/환자 마커·클릭 상세(환자=온디맨드 PHI)
- **모니터링**: Prometheus `/metrics` (병상·기기·ICU·ER·OR·알림 게이지)

## 5. 연동 접점
| 시스템 | 방식 | 인증 |
|--------|------|------|
| HIS (Hospital RUN) | REST `/api/v1/*` + **FHIR R4** `/fhir/R4/*` | REST=트윈 서비스계정(role READ) · **FHIR=SMART Backend Services**(client_credentials·system/*.read — v1.20.87 전환, 레거시 Bearer는 HIS 역할 게이트로 403·폴백만), 공개 `https://his.example.org` |
| PACS (Orthanc) | DICOMweb `/dicom-web/` | Basic |
| AI (WeRU.B) | REST `example.org/ollama` (predict는 `{patient_data}` 계약) | X-Medical-Key + gpuKey |

## 6. 보안 / PHI 포지션
- **하이브리드 PHI**: 트윈 DB에 PHI 미저장(파생지표·식별자·집계만). 환자명/진단텍스트/주호소/생년월일 없음.
- **온디맨드 PHI**: 환자 상세는 클릭 시 HIS FHIR 실시간 조회 + **감사로그(ATNA 지향, `PHI_ACCESS`)**.
- 인증(API 키), 최소권한(READ+영역별), 무영향(격리 네트워크/DB).
- 규제([governance](02-design/patient-twin-governance.md)): 동의 게이트 라이브(HIS 동의 API), IEC 62304 예비 Class A + 참고용 disclaimer.
- 규제 산출물([05-regulatory](05-regulatory/README.md)): SBOM(CycloneDX)·SOUP 20종·[V&V](05-regulatory/vnv-protocol.md)(S1~S9 + **S10 LLM [표6] 성능검증**)·[FMEA](05-regulatory/fmea-worksheet.md)(**26 고장모드** — F1~F15 기본·F16~F19 Pulse·**F20~F26 LLM 위해**·⚠️조치 필요 2건)·[PCCP](05-regulatory/pccp-draft.md)(계수 C1~C4 + **LLM 변경 L1~L6**)·IEC 62366·CEP.
- **식약처 LLM 가이드라인**(안내서-1511-01, 2026-06-30): 트윈=**유형② 상용 LLM 어플리케이션**(외부 AI 서버 소비). LLM 출력은 **의무기록에 직접 기록되지 않으며**(SBAR 결정론적·SOAP 임상의 작성·MCP writeback 게이트), **정량 임상 산출(위험점수 24종·NEWS2·eGFR)은 LLM 비경유**. 프롬프트는 `twin/prompts.py` 버전 형상관리(§11)·추론 파라미터 고정(§11: `/v1` temp 0.2·seed 42·max_tokens 2048·**결정성은 seed로**)·상용 LLM 버전 고정(§12: `qwen2.5:7b`/`845dbda0ea48` + 6h 라우팅 폴링 드리프트 감지).
- **V&V S10 [표6] 3종 전건 PASS**: 재현성(4시나리오×10회 완전 동일)·수치 충실도(입력 검사값 왜곡 0)·groundedness(무관 근거 0·confidence≥0.49). 하니스 `scripts/vnv_s10_*.py`로 **재실행 가능한 증거**.
- **잔여 게이트**: 유형①/② 최종 판정(식약처 질의서 초안 완료·제출은 조직) · F23 자동화 편향(IEC 62366 평가) · F24 데이터 편향(모델 카드 인구통계 상류 미공개→자체 하위그룹 측정 경로) · S10-2 진단·약물 환각 정답셋 · 근거 URL/DOI(AI 서버 코퍼스).

## 7. 운영 런북
```bash
# 배포 (서버 ~/twin)
docker compose --profile web up -d --build
# 검증
curl -s localhost:8200/health/deps           # 연동 all_ok
curl -s localhost:8200/metrics                # Prometheus
docker compose logs -f twin-worker            # 인제스트(60s)/알림
# 환경: .env (서버 로컬, gitignore) — HIS/AI/DB/TWIN_API_KEY
```
- 테스트: `docker run --rm -v .../tests:/app/tests twin-app pytest` (백엔드 **842 passed**·웹 Vitest)
- nginx: `deploy/nginx-twin.conf` (twin.example.org → 3500)

## 8. 외부 자원 필요 (잔여)
1. **GPU/HPC** → Phase 4 장기/생체 트윈
2. **HIS팀**: Prometheus scrape 타깃 추가(모니터링 통합), 동의 API 매핑(Q2 동의 게이트), IEC 62304 등급(Q3)

## 9. PDCA 산출물 색인
- Plan: `01-plan/` (플랫폼·환경·검증·레퍼런스·features/*)
- Design: `02-design/` (ADR-001·features/*·governance)
- Analysis: `03-analysis/` (phase1·device·patient·ops 갭분석)
- Report: `04-report/` (phase1·device·patient·ops 완료보고)

## 10. 코드 구조
```
services/twin/twin/   FastAPI 라우터 20개(patients·twins·simulations·kpi·alerts·alert_rules·audit·
                      briefing·cds·health·imaging·knowledge·metrics·organ·persona·scenarios·
                      stream·synthea) ~100 엔드포인트 · clients(his/orthanc/ai/pulse) ·
                      ingest · sim(des/calibration/cardiac_lr1) · risk(clinical·kcvd·prevent·
                      score2ap·pce·afib·inpatient·wells·news2·pneumonia·liver·prognostic·drift 등 18)
                      mcp_server · identity · security · writeback · wchannel · circuit ·
                      drift_monitor · audit · log_scrub · alerts · models · main · worker · alembic
services/twin-web/    Next.js: 대시보드·/patient/[id]/chart(POMR 12탭)·/3d·/organ·/imaging·
                      /manual·/ops·/audit·/knowledge·/smart · app/api/twin(서명 프록시)·middleware
deploy/               nginx·deploy.sh·README
```
