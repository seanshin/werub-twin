# 메디컬 디지털 트윈 서비스 (Medical Digital Twin)

> 🌐 **라이브: https://twin.example.org** · 📘 **종합 개요: [docs/00-PROJECT-OVERVIEW.md](docs/00-PROJECT-OVERVIEW.md)** · 🔬 **기술 기반(이론·논문·OSS): [docs/00-TECH-FOUNDATIONS.md](docs/00-TECH-FOUNDATIONS.md)** · 🤝 **외부 핸드오프: [docs/HANDOFF.md](docs/HANDOFF.md)**
> **v1.20.88** · 🔎**핫픽스 상세 검토 보완** — SMART 허용목록 밖 3종(약물·알레르기·Encounter)이 **overview/clinical/SBAR/아바타를 전면 502**로 만들던 것 → best-effort 부분 열화(fetchErrors·None≠0 표면화) + 폴백 **플래그 스래싱 수정**(denied≠채널 불능·거부 리소스 TTL 캐시) + drug-check 게이트 명시(오표시 제거). 903 passed(+6). <sub>v1.20.87: SMART 전환 핫픽스.</sub>
> **v1.20.87** · 🚑**핫픽스: HIS 레거시 FHIR 403 → SMART 폴백/전환** — HIS가 FHIR 정본(SMART Backend Services)을 레거시 Bearer 차단으로 강제(전 환자 403·위험카드 전면 오류) → `_fhir_get` 폴백+세션 수명 SMART 우선+양방향 복귀. 실사용 브라우저 검증 중 포착. 897 passed(+3). <sub>v1.20.86: 최상위 문서.</sub>
> **v1.20.86** · 📚**최상위 문서 갱신(v1.20.81~85 아크)** — 드리프트 가드 **첫 실전 발화**(3문서 v1.20.79 vs 코드 v1.20.85=패치 6>예산 5) 대응: OVERVIEW 아크 요약+교훈 3건·TECH 추가분(UACR·GBS·BISAP)·HANDOFF 버전. <sub>v1.20.85: BISAP 결선.</sub>
> **v1.20.85** · 🥞**신규 도메인: 급성 췌장염 — BISAP 결선** — Wu Gut 2008 전사(BUN·의식 GCS<15·**SIRS 자동 판정**·나이·흉수, <2점 <1%·≥3점 5–20%)+의식=HIS GCS/ACVPU 소싱+WBC 오염 방지(요 에스터라제 배제)+번들 10종+스펙 §8.2·논문집 09. **5차 검색 무의존 후보 전건 소진**. 894 passed(+5). <sub>v1.20.84: 정리 트랙.</sub>
> **v1.20.84** · 🧹**리뷰 잔여 정리 트랙(무회귀)** — 계산기 5종 클램프/단위상수 통일(`risk/_util.py`)·데드코드 제거(KDIGO 중복 매핑·상시-거짓 가드)·MELD 밴딩 통일·trajectory 핫패스 3컬럼 select·**SMART 보조 소싱 실패를 500 대신 빈 Bundle 강등**(6개 호출부). 889 passed 무회귀. <sub>v1.20.83: GBS 결선.</sub>
> **v1.20.83** · 🩸**신규 도메인: 소화기 출혈 — Glasgow-Blatchford 결선** — 5차 검색 발굴 자동계산형(BUN·Hb·활력·병력, 내시경 불요·max 23) 전 스택 결선: 배점 전사(Blatchford Lancet 2000·**0–1점 외래 가능**=Stanley BMJ 2017/NICE)+**Hb 오염 방지**(HbA1c·MCH 배제)+`/gi-bleed-risk`+번들 9종+신체지도 소화기 존+스펙 §8·논문집 08. 889 passed(+7). <sub>v1.20.82: PREVENT UACR 결선.</sub>
> **v1.20.82** · 🧮**PREVENT base+UACR·full 결선(#8 계수 게이트 해제)** — 보류 사유였던 "supplement 미전사" 계수가 **오픈소스 공개**(PooledCohort xlsx·CRAN preventr, SCORE2-AP 패턴)로 확인 → 프로그램 추출 + **Khan S12 worked example 10/10 정확 재현**(SDI 결측=한국 경로 포함). ACR→base+UACR·ACR+HbA1c→full 자동 선택, #8 사전배선 ACR 즉시 전달. 882 passed(+5). <sub>v1.20.81: 리뷰 결함 10건 수정.</sub>
> **v1.20.81** · 🩺**위험엔진 정밀 리뷰 — 확정 결함 10건 수정** — `/code-review high` 8각 분석: afib **HAS-BLED 자동인자 상시 유실**(Query 센티널)·what-if 델타 오염(inputs 에코 불완전)·eGFR 침묵 남성 폴백·PCE 음수 500·Child-Pugh 미인식 등급 무언 강등·PREVENT 30년식 연령 외삽·UKPDS 유병기간 항·**임신 적응 게이트 결선**·trend 24h 윈도 허위 표기·CDS "None%" 발송. + 병행 델타 감사(치명 0): smart.ts **클레임 부재 거부**·카탈로그 체커 단어경계. 877 passed(+10)·vitest 80. <sub>v1.20.80: 문서 드리프트 CI 가드.</sub>
> **v1.20.80** · 📚**최상위 문서 갱신 + 드리프트 CI 가드** — OVERVIEW·TECH가 **11개 릴리즈**, HANDOFF가 9개 뒤처진 채 "최종 갱신"을 주장하던 것 발견·갱신(v1.20.73~79 아크 요약·모델 카탈로그 링크·Cerno 전달 완료·SMART 종단 확증 대기 등재) + **`check_doc_version_drift`**(패치 예산 5 초과·마이너 상승 시 CI red·종단 발화 검증). 교훈=stale 체커도 **적용 범위가 곧 사각**. <sub>v1.20.79: 잔여 완결성 종결.</sub>
> **v1.20.79** · 🧾**잔여 완결성 종결** — [완결성 계획](docs/01-plan/enhancement-plan-2026-07.md) 코드 대조 감사(§상태 감사): **SBOM 실제 누락 수정**(`fhir_core` 직접 핀인데 cyclonedx.json 미등재 → 20 컴포넌트·문서 개수 정합) · 오염 방지 경계 테스트 신설(분석물질 매칭 회귀 고정) · 매뉴얼 PE 중증도 행 추가 · **Cerno 회신 전달 완료**(확인 결과 이미 RS256 전용 → 기록 정합·스윕 결과 공유). 무의존 잔여 0(D1만 HIS 게이트). 867 passed. <sub>v1.20.78: P1b 번들 전환.</sub>
> **v1.20.78** · ⚡**성능·UX 트랙 완결 — P1b A/B 채택·프론트 전환** — prod A/B 실측(번들 **HIS 7콜** vs 개별 30콜·지연 동급) → RiskTab 번들 프리로드(실패 시 개별 폴백·임상 입력은 개별 재조회 불변). **위험탭 HIS 30→7콜(77%↓)·차트 전체 39→16콜**. U3=단일 로드로 자연 해소. 기획서 P0~P3·U1~U4 전 항목 완료. <sub>v1.20.77: 번들 구현+실측 39콜.</sub>
> **v1.20.77** · ⚡**성능·UX 강화 3차 — P1b 번들(A/B 대상)** — prod P0 실측 확정(차트 1회=**HIS 39콜**·위험탭 카드만 30콜) → `HISClient` **요청스코프 메모**(`request_memo` — 요청 수명·PHI 저장 아님·계측은 실호출만) + `GET /patients/{id}/risk-cards`(카드 8종을 기존 함수 그대로 1회 소싱 일괄·카드별 실패 격리·오버라이드는 개별 유지). 프론트 전환은 A/B 실측 게이트 통과 시. 863 passed. <sub>v1.20.76: U1 완결·U2·P3.</sub>
> **v1.20.76** · ⚡**성능·UX 강화 2차** — **U1 완결**: 8개 위험 카드 전부 ✎ 임상 입력(`choice` 등급·Caprini factors CSV 포함·"이번 조회에만 적용") · **U2**: 활력 동의 일괄 배너(요약 보드는 기존 ZoneNav/BodyMap 충족 확인) · **P3**: Imaging/Trend/Cds 탭 dynamic import. 858 passed·vitest 79. 잔여=P1b(prod P0 실측 선행)·U3. <sub>v1.20.75: P0 계측·P2 keep-mounted.</sub>
> **v1.20.75** · ⚡**성능·UX 강화 1차**([기획서](docs/01-plan/features/perf-ux-enhancement.plan.md)) — **P0 계측**(라우트 템플릿별 p50/p95·요청당 HIS 호출수 → `/metrics`·비PHI) · **P2 탭 keep-mounted**(재방문 refetch 0·↻ 갱신) · **U1 임상 입력**(`ClinicalInputs` — 트로포닌/RV/혈역학/착란 등 오버라이드를 화면 폼으로·"이번 조회에만 적용" 4카드 배선) · **U4 실패 카드 가시화**(재시도 버튼). 858 passed·vitest 78. <sub>v1.20.74: 근거 토글 세밀화.</sub>
> **v1.20.74** · 🔎**근거 토글 전면 세밀화** — 위험 카드 ⓘ를 구조화 상세(변수·가점 행, 등급/사망률·CI 밴드, 적용/한계)로 격상 + **주요 논문 완전 인용·클릭 링크**(`refs`·검증 직링크/PubMed만·추측 URL 금지·테스트 강제). 전 25항목을 코드 전사값과 대조 세밀화, 부수로 liver.py 인용 오기(Kamath NEJM→Hepatology 2001) 정정. vitest 74. <sub>v1.20.73: PE 중증도+모델 카탈로그.</sub>
> **v1.20.73** · 🩺**공표 점수 확장: PE 중증도 + 모델 카탈로그** — **PESI·sPESI**(확진 PE 30일 사망·Aujesky 2005/Jiménez 2010)와 **2026 AHA/ACC 급성 PE 임상분류 Category A–E**(첫 미국 통합 가이드라인·massive/submassive 폐기) 결선: Wells(진단)→중증도→처분 경로 완결(`/pe-severity`·`PeSeverityCard`·자동소싱+임상 입력 fail-safe). + **[모델 카탈로그](docs/02-design/model-catalog.md)** 신설(전 모델의 백서/명세/원 출처 링크 인덱스)·**CI 등재 강제**(`check_regulatory_docs.py` — 신규 모듈 문서화 누락 시 red)·카드 ⓘ에서 논문집(`/clinical-papers.html`) 직링크. 854 passed. <sub>v1.20.72: FHIR 검증기 전이 의존 핀.</sub>
> **v1.20.72** · 🔒**FHIR 검증기 무력화 근본 원인 해소** — `fhir.resources 8.3.0`이 전이 의존 `fhir_core`를 핀하지 않아 환경마다 다르게 해소되는데, `fhir_core 1.1.9`가 `annotated_types 0.8.0`이 제거한 `SLOTS`를 임포트해 `ImportError` → **soft-skip으로 writeback 안전 게이트가 조용히 꺼짐**(CI 실측·재현 확인). `fhir_core==1.1.10` 명시 핀. 교훈=안전 게이트 SOUP의 전이 의존은 직접 핀. <sub>v1.20.71: CI RED 복구+검증기 관측. v1.20.70: SMART RS256(JWKS).</sub>
> **v1.20.71** · 🔧**CI RED 복구**(9일째 red) — trivy 설치 경로(자체호스트 러너 권한)·setuptools PYSEC-2026-3447 평가 후 문서화 수용(sdist 빌드 전용 벡터·neurokit2 상한으로 상향 불가) + **FHIR 검증기 무력화 관측 신설**(`/health/deps.meta.fhirValidator`·설치 결함/로직 결함을 가르는 진단 테스트). 프로덕션 검증기는 정상 실측 확인. <sub>v1.20.70: SMART RS256(JWKS).</sub>
> **v1.20.70** · 🔑**SMART id_token RS256(JWKS) 전환 — 로그인 전면 중단 복구**. HIS가 `client_secret` 해시 저장(4386c4e2) 후 같은 필드로 HS256 서명하던 id_token이 원리적 검증 불가가 되어 RS256+JWKS로 전환(64f7d1ff)했는데, 트윈은 `alg!=="HS256"`에서 조기 탈락해 **SMART launch가 전부 조용히 실패**하고 있었다(Cerno 파일럿팀 제보). JWKS 공개키 검증·kid 회전 재페치·신뢰 호스트 한정 페치로 수정, HS256 폴백은 두지 않음(alg 혼동 차단). 계약 테스트 14·웹 vitest 72. <sub>v1.20.69: 전체 검토 후속 경미 정리.</sub>
> **v1.20.69** · 🧹**전체 검토 후속** — 4-에이전트 전체 검토로 내부 문서 정합 갱신(위험모델 거버넌스 preferred 교정·OVERVIEW/TECH/HANDOFF 버전·MCP 비식별 문서화·stale 체커 강화) + 경미 코드 정리(NEWS2 docstring 정합·Pulse 서킷 등록). <sub>v1.20.68: 보안 결함 3건+MCP 비식별. v1.20.67: 신원 헤더 서명.</sub>
> **v1.20.66** · 🔒**Redis 인증 강제**(requirepass) — SMART per-user 토큰(살아있는 HIS access_token) 평문 저장인데 무인증이던 것을 `requirepass`로 보호(컨테이너 내 탈취·IDOR 우회 차단). `${VAR:?}`로 미설정 시 기동 실패. URL 단일 연결이라 코드 무변경. <sub>v1.20.65: A3 미인증 PHI 접근 차단.</sub>
> **v1.20.65** · 🔒**보안 하드닝** — 4영역 병렬 검토에서 **라이브 확증 Critical**: 미인증 원격 PHI 접근(staged 세션 예외 + `..%2F` traversal → 프록시 정규화로 인증 없이 PHI 라우트 도달). 수정: `lib/pathGuard.ts` 심층방어 2중(traversal 탐지·staged 단일세그먼트 제한·프록시 세그먼트 검사)·회귀 8. + imaging `clinical_info` PHI 가드(A-1)·worker 로그 스크럽(C-1). 807 passed. <sub>v1.20.64: 14b 원인 규명.</sub>
> **v1.20.64** · **14b 비결정 원인 규명**(v1.20.63 자성 정정) — AI 서버 조사로 원인은 **표본 부족이 아니라 KV/프리픽스 캐시 콜드/웜**임이 밝혀짐(순차 8회 중 **첫 호출만 다르고 7회 동일**·배칭 가설은 A/B로 기각). 트윈 실측 재확인: 웜 상태·**여러 환자 교차 패턴에서 14b·7b 모두 결정적**. → 하니스에 **워밍업 1회** 추가·"N=5 부족" 교훈을 **캐시 상태 통제**로 정정. 14b는 워밍업 프로토콜 시 채택 가능(재전환은 별도 결정). <sub>v1.20.63: 14b 롤백.</sub>
> **v1.20.63** · 🔙**14b 전환 롤백** — 동등성 비교가 **N=5로 부족**해 14b 비결정성을 놓쳤고, 배포 후 S10-1(**N=10**)에서 **고유 출력 8개**로 드러나 즉시 롤백(7b 복귀·약 40분 노출). 비교 하니스 N 5→10 상향·오판 사례 경고 명시. **교훈: [표8-1] "성능 확인"은 표본이 불충분하면 확인이 아니다.** 하니스가 배포 후 검증에서 잡아냄. <sub>v1.20.62(롤백됨): 14b 전환 시도.</sub>
> **v1.20.62** · **LLM 7b→14b 전환**(PCCP L1 첫 적용·⚠️롤백됨) — [표8-1] 경미 판정 조건을 `vnv_model_comparison.py`로 실측 확인 후 전환: 재현성·구조·언어·수치 **전건 동등**, 출력 풍부도 10→15, 지연 6.0→13.5s(2.3×·CdsTab 비동기 로딩이라 차트 미차단). digest `7cdf5a0187d5` 갱신·파라미터 불변. <sub>v1.20.61: S10-3 게이트 복원.</sub>
> **v1.20.61** · **S10-3 전건 PASS·게이트 복원**(FMEA F20 RPN 24→16) — 무관 입력 근거 **3.0→0.8→0.0**. v1.20.56에서 "트윈 보장 불가"로 뺐던 무관 차단 게이트를 서버의 RRF 원인 수정 후 **복원**(보장 범위가 넓어지면 게이트도 올린다). V&V S10-3 ✅PASS·잔여=URL/DOI(코퍼스). <sub>v1.20.60: confidence 전환.</sub>
> **v1.20.60** · **근거 필터 confidence 전환**(S10-3 완전 분리) — AI 서버가 S2·S1을 서버측 결함으로 확인·수정. **relevance는 RRF 순위점수라 유사도 정보가 원리적으로 부재**(트윈이 못 거르던 실제 원인) → 서버가 `confidence`(0~1 코사인) 신설. 실측 임상 0.503~0.715 vs 무의미 0.402~0.474 → 임계 0.49로 **완전 분리**(완화→완전 차단). `source`에 발행기관 노출·`models` 맵 직접 digest 대조. 805 passed. <sub>v1.20.59: 모델 교체 감지 폴링.</sub>
> **v1.20.59** · **LLM 모델 교체 감지 폴링**(request3 ③ 완결) — 워커가 6h 주기로 라우팅 digest 대조(`llm-model-status` 영속) → 불일치 시 `llm_model_drift` 알림(모델·expected→live·엔진 명시·48h 신선도 가드·복귀 시 자동 resolved). 가이드라인 p.27 "제조사가 변경을 인지하기 어렵다" → **인지 자체가 규제 요건**. 803 passed. <sub>v1.20.58: 라우팅 파싱 실측 정정.</sub>
> **v1.20.58** · **라우팅 digest 파싱 실측 정정** — v1.20.57 파싱이 추측 구조라 prod에서 unknown → 실 계약(`routes` 하위·pipeline·`/v1`은 model=None 호출자명시) 확인 후 정정. **qwen2.5:7b digest=845dbda0ea48 고정값 일치 확인**. 판본 3요소(digest+태그+엔진 ollama/0.30.11) 보고. 799 passed. <sub>v1.20.57: request3 대응(digest·가드·컨텍스트).</sub>
> **v1.20.57** · **AI 서버 request3 대응**(digest 고정·드리프트 감지·가드 반영) — ②`ai_chat_model_digest`(R2 회신)+`check_chat_model_drift()`(라이브 digest↔고정 대조·[표8-1] 변경 경고)·신청서 §12 기재 ①§0 가드 활성화로 파인튜닝 모델 구조적 차단(FMEA F24 라우팅 드리프트 잔여위험 해소·PCCP §1.3) ⑥컨텍스트 초과 안전 처리 확인. 잔여=질의서·정답셋·아바타(게이트). 797 passed. <sub>v1.20.56: S10-3 하니스 정직화.</sub>
> **v1.20.56** · **S10-3 하니스 정직화** — v1.20.55 '무관 근거 0 차단' 정정: 벡터검색은 무작위 토큰에도 근거 근사매칭 → '0 차단'은 트윈 보장 불가. 게이트를 트윈 보장분(관련 확보·출처 무결)으로 재정의, relevance 필터는 **완화**로 정량화(무관 입력 3.0→0.8개). 완전 차단은 AI 서버 랭킹 게이트. 교훈: 검증 게이트는 '이상'이 아니라 '실제 보장 가능한 것'에. <sub>v1.20.55: 근거 관련성 필터.</sub>
> **v1.20.55** · **근거 관련성 필터**(evidence 오인용 차단) — S10-3 검증 중 `cite()`가 AI 서버 `relevance` 신호를 버려 **무관 키워드에도 근거 반환**([표7-1] 오인용) 발견. 실측 임계(관련 1.4~1.7 vs 무관 ~1.0 → 1.3) 도출·`evidence.cite()` 필터 추가(max_items 필터 후 적용). V&V S10-3 하니스 프로덕션 PASS(무관 차단). 잔여: source url은 AI 서버 미채움. 795 passed. <sub>v1.20.54: S10-2 수치 충실도.</sub>
> **v1.20.54** · **V&V S10-2 수치 충실도 검증** — `scripts/vnv_s10_faithfulness.py`(실 AI 규칙 기반)로 LLM이 입력 검사값(eGFR·HbA1c·EF·SBP)을 왜곡하지 않는지 검증. 3시나리오×5회 **전건 PASS**([표7-2] 수치 왜곡 0건). 초판이 guidance 관리목표(혈압 140 이하)를 왜곡 오탐 → **현재값(status+cautions) vs 목표값(guidance) 구분** 정련. FMEA F21 반영·판정 회귀 `test_vnv_s10_faithfulness.py`. 792 passed.
> **v1.20.53** · **V&V S10-1 재현성 정식 검증** — `scripts/vnv_s10_reproducibility.py`(실 AI N=10 하니스) 4 임상시나리오×10회=40호출 **전건 PASS**(재현성·구조 무결·중국어 0). 초판이 정상환자 빈 cautions를 오탐 → 파손(v1.20.51)과 정당한 빈 것을 원문 JSON 유효성으로 구분하도록 정련. **FMEA F26 RPN 6→3**·PCCP §1.2 성능기준선 부분충족(L5 경미판정 근거)·판정로직 회귀 `test_vnv_s10_harness.py`. 786 passed.
> **v1.20.52** · 🔥**긴급: temperature=0 출력 파손 수정** — v1.20.51 배포 직후 E2E에서 `cautions`/`guidance` 유실 발견(qwen2.5가 한국어→중국어 붕괴 + JSON 배열 미닫힘·`finish_reason=stop`이라 잘림 경고도 미포착). **결정성의 수단은 seed이지 greedy가 아님**을 실측 확인 → `seed=42`+`temperature=0.2`로 결정성·출력 유효성 동시 확보(3회 동일·cautions 2/guidance 4). 교훈: [표7-7] 비결정성 통제와 [표7-2] 정보누락 통제는 상충 가능. 777 passed.
> **v1.20.50** · **규제 문서 stale 자동 검증**(CI 게이트) — `scripts/check_regulatory_docs.py`가 코드(SSOT)에서 사실을 읽어 '현재 상태' 문서의 stale을 탐지(K-CVD 활성·FMEA 고장모드 수·AI 서킷 배선·버전 헤더 4규칙·`--selftest` 자기검증). changelog·report는 시점 스냅샷이라 제외. 세션 내 stale 6건 재발의 근본 처방. <sub>v1.20.49: AI 클라이언트 서킷브레이커(P5·`_request` 단일 진입점·R3 선행 리팩터).</sub>
> **v1.20.49** · **AI 클라이언트 서킷브레이커**(INV-AVAIL-01 P5 해소) — `clients/ai.py::_request` 단일 진입점으로 23개 호출부를 `breaker("ai")` 경유(연속 5xx·연결 예외 시 open·read 180s 매달림 회피·4xx 미트립·ping 미경유·`KNOWN_CIRCUITS=("his","ai")`). HIS 서킷과 비대칭 종결. **R3(`/v1` 전환·추론 파라미터 고정)의 단일 변경점** 겸함. 773 passed. <sub>v1.20.48: README·OVERVIEW 최신화.</sub>
> **v1.20.47** · **식약처 LLM 가이드라인 대응** — 신규 발행 「거대언어모델(LLM) 기반 디지털의료기기 허가·심사 가이드라인」(안내서-1511-01, 2026-06-30)에 트윈을 **유형② 상용 LLM 어플리케이션**으로 대조. **(1) 안전 결함 해소(v1.20.46)**: `evidence.cite()`가 출처 부재 시 LLM 답변 본문을 `근거: [1] AI 근거 요약`으로 환자 차트에 표시하던 폴백 제거([표7-1] 정보생성 오류 직결·회귀 고정). **(2) 규제 산출물 3종**: FMEA에 **LLM 고유 위해 7종 등재**(F20~F26·**조치 임계 초과 2건 신규 식별** — F23 자동화 편향 RPN 48·F24 데이터 편향 RPN 32, 원인은 통제 부재가 아닌 **정량 검증 미실시**)·V&V **S10 [표6] 주요기능 성능검증**(LLM-as-judge 인허가 단독검증 불가 명문화)·PCCP **§1.1 [표8] 변경 L1~L6**(*경미 판정은 전부 성능 기준선 조건부 → 기준선 없으면 전건 중요한 변경*). **(3) 프롬프트 버전 형상관리**: `twin/prompts.py` 정본 레지스트리(`narrative@1.0.0` 등·`meta.promptVersion` 노출·변경 규약 PATCH/MINOR/MAJOR↔경미/영향평가/중요). **(4) AI 서버 협의**: 1차 R1~R5 **회신 완료**(근거 sources[]=DB 검색 확인·컨텍스트 초과 시 에러 반환) → 2차 Q1~Q4 대기(**유형①/② 판정**·모델 표·충실도 평가 채점방식). **구조적 강점 명문화**: LLM 출력의 **의무기록 미도달**(SBAR 결정론적·SOAP 임상의 작성·MCP 게이트) + **정량 임상 산출의 LLM 비경유**. 766 passed·prod E2E 검증.
> <sub>v1.20.44: **아키텍처 불변식 감사 + PHI 하드닝** — 10 INV §7 감사(4에이전트 병렬·베이스라인 보고서) → **유일 BLOCKER(INV-TEL-01 로그 식별자 유출) 해소**(`twin/log_scrub.py`) + WARN 2건 하드닝(Apprise PHI 마스킹·`audit_logs` append-only 트리거). **BLOCKER 0·전체 PASS**, 잔여는 운영 세팅(P1/P2)·non-blocking(P5 AI 서킷). 759 passed.</sub> <sub>v1.20.39~41: README 최신화·매뉴얼 인벤토리 MELD 3.0(완결성 C3)·위험카드 입력 가용성 메시지 공통 컴포넌트 `CardNote`(완결성 D2). v1.20.38: 의료진 검토용 임상 알고리즘 논문집(도메인별 8편)+앱 자체 호스팅 `/clinical-papers.html`+PDF 저장.</sub> <sub>v1.20.36~37: **근거 추적 완결**(RiskTab CVD 다모델·eGFR·NEWS2·종합지수 계산식 ⓘ 토글·완결성 회귀 테스트)·매뉴얼 링크. v1.20.33 MELD 3.0. v1.20.34~35: HIS 429 백오프+브라우저 동시성 제한. Pulse 환자별 정밀 캘리브 설계+P0 스캐폴드.</sub> <sub>v1.20.28: 위험평가 UX 신체지도 위험 오버레이+클릭 내비(Phase 2). v1.20.27: 신체지도 존 앵커 내비(Phase 1). v1.20.24~26: SMART FHIR 활성화·E2E·계약 고정. #2 CT 볼륨 정합 해소.</sub> <sub>v1.20.24~26: SMART FHIR 활성화·E2E·계약 고정. v1.20.22~23: SMART FHIR 사전배선+SmartClient 발급+CVC. v1.20.19~21: Wells DVT·Caprini·임상입력 소싱.</sub>
> <sub>**v1.20.23** · SMART FHIR 활성화: SmartClient 발급 + 중심정맥관 소비(#447)</sub> — HIS SmartClient 발급(블로커 해소)·credential 주입 활성화 + CVC 소비(HAI 감시 라인·Caprini 2점) + 수술시간 파생 확인. HIS 계산 Child-Pugh/MELD authoritative·GCS/ACVPU→착란·Procedure→수술. 737 passed·tsc·vitest 32·next build. <sub>v1.20.22: SMART FHIR 사전배선. v1.20.21: 임상 입력 소싱(HIS 게이트·Condition 자동감지). v1.20.20: VTE 도메인 완결(Caprini). v1.20.19: Wells DVT + Child-Pugh. v1.20.15~18: 간질환·폐렴·PE. v1.20.12~14: 분석물질 오염 클래스 스윕.</sub> <sub>v1.20.21: 임상 입력 소싱(HIS 게이트 #9~12·Condition 자동감지). v1.20.20: VTE 도메인 완결(Caprini). v1.20.19: Wells DVT + Child-Pugh. v1.20.15~18: 간질환·폐렴·PE. v1.20.12~14: 분석물질 오염 클래스 스윕.</sub> <sub>v1.20.20: VTE 도메인 완결(Caprini). v1.20.19: Wells DVT + Child-Pugh. v1.20.18: Wells PE. v1.20.15~17: 간질환(FIB-4·APRI·MELD-Na·Child-Pugh)·폐렴(CURB-65). v1.20.12~14: 분석물질 오염 클래스 스윕. v1.20.11: 입원 위험 점수 확장(Padua·KDIGO AKI·AWOL).</sub> <sub>v1.20.9: LR1 이온 모델 임상 신호 연결(전기생리 안정성). v1.20.8: 심장 0D 이온 모델(Luo-Rudy 1991). v1.20.7: FHIR writeback R4B 검증.</sub> <sub>v1.20.8: 심장 0D 이온 모델 고도화(toy FHN → Luo-Rudy 1991·오프라인 Myokit 검증소스 numpy 이식·런타임 의존 0). v1.20.7: FHIR writeback R4B 검증(SaMD 안전).</sub> <sub>v1.20.7: FHIR writeback R4B 검증 하드닝(SaMD 안전·SOUP-20). v1.20.6: 사용 매뉴얼(`/manual`). v1.20.4: SCORE2-AP 활성화.</sub> <sub>v1.20.6: 사용 매뉴얼(`/manual`)+정보 노출. v1.20.5: SCORE2-AP UI 노출. v1.20.4: SCORE2 Asia-Pacific 활성화(50M·Low → **10.3%** 재현).</sub> <sub>v1.20.5: SCORE2-AP 임상 UI 노출(RiskTab 다모델 비교). v1.20.4: **SCORE2 Asia-Pacific 활성화**(보류 게이트 개방·worked example 50M·Low → **10.3%** 재현·백엔드 665 passed).</sub> <sub>v1.20.4: **SCORE2 Asia-Pacific 활성화**(보류 게이트 개방·여성 β·S0 검증취득[CRAN RiskScorescvd]·worked example 50M·Low → **10.3%** 재현·비당뇨 대상·거버넌스 §7 정합·FHIR writeback 미영향·백엔드 665 passed). <sub>v1.20.0~3: MCP-FHIR 질의 서버(15도구·writeback 4중 게이트·연동 검증).</sub> <sub>v1.19.0: Pulse 생리엔진(비동기 예후 What-if·NEWS2 예측형). v1.18.0: POMR UX 전면 개편(12탭·플로우시트·`/ops`).</sub>
> <sub>v1.16: NEWS2 조기경보·SCORE2-AP·PCCP · v1.15: K-CVD 라이브+규제준비(SBOM·SOUP·V&V·FMEA) · v1.14: PREVENT+아바타 R1R2R3 · v1.11: 아바타 C단계 · v1.9: AI 의료 API 4종 · v1.6: 확장 v2 · v1.5: 보안 하드닝</sub>


병원 운영·기기·환자·장기를 모델링하는 **분리형 디지털 트윈 서비스**.
기존 **Hospital RUN(HIS)** · **Orthanc(PACS)** · **WeRU.B(메디컬 AI)** 를 소비하여,
HIS가 제공하지 않는 **예측 What-if 시뮬레이션 + 통합 트윈 + 3D 시각화**를 더한다.

> 아키텍처 결정: [docs/02-design/ADR-001](docs/02-design/ADR-001-separate-twin-service.md)

## 구성 (Docker Compose)

| 서비스 | 역할 | 기술 |
|--------|------|------|
| `twin-api` | 트윈 레지스트리/상태 API, 시뮬 잡 접수 | FastAPI |
| `twin-worker` | 예측 DES 실행 + HIS 인제스천 | SimPy + APScheduler |
| `twin-postgres` | 트윈 자체 DB (레지스트리/상태/잡) | PostgreSQL 16 |
| `twin-redis` | 잡 큐 / 이벤트 | Redis 7 |
| `twin-web` | 3D/대시보드 (옵션 `--profile web`) | Next.js |

## 빠른 시작 (로컬)
```bash
cp .env.example .env          # 값 입력
docker compose up -d --build  # 백엔드
# http://127.0.0.1:8200/docs  (API 문서)
docker compose --profile web up -d --build   # 대시보드 http://127.0.0.1:3500
```

## 배포 (서버)

## v1.5 고도화 (보안·격리 하드닝)
- **보안 점검(code-analyzer) 5/5 수정·검증**: write-back IDOR → **per-user SMART 토큰**(환자 스코프, HIS 강제·타환자 403) · **id_token HS256 서명검증**(client_secret·iss·aud·exp·fail-closed) · SMART **iss 화이트리스트**(client_secret SSRF 차단) · fhirUser 엄격 파싱 · 외부 에러 누출 차단
- **RAG 의료진 개인별 격리**: AI 서버 metadata filter(owner/ns) 서버측 + 호출측 안전망 → 교차 누출 0(라이브 E2E)
- **AI predict 캐싱**: 입력 불변 시 재호출 스킵(해시 지문, 비PHI) → AI 호출 ~99.9%↓·rate-limit 회피
- **per-user write-back 종단 검증**: 동일환자 RiskAssessment/SBAR 201 · 타환자 403(IDOR 차단)

## v1.4 고도화 (HIS 심층 연계 완성)
- **SMART on FHIR**(A4-2): EHR launch → authorize(PKCE S256) → callback(token) → Patient-360, `fhirUser`→트윈 세션 매핑. `/smart/launch`·`/smart/callback`(confidential client). 종단 검증.
- **영상 매핑**(A4-1): HIS DicomStudy(MRN↔StudyInstanceUID) → Patient-360 영상 차원·studyUid로 Orthanc 판독 연결.
- **FHIR write-back**(A4-3): 트윈 검증 위험 → HIS `RiskAssessment` 기록(온디맨드·**AI-flag 필수**·동의게이트·양측 감사). Patient-360 "차트에 저장".
- **일반병동 활력 트윈**(A3): HIS 동의게이트 vitals(HR/혈압) → 심혈관 캘리브. **동의 게이트**(A2)·**Prometheus 모니터링**(A1·`twin_circuit_open` 등 알람).
- **알림 라우팅**: 신규/재발 알림 비PHI 집계를 webhook(Slack 호환) push.

## v1.3 고도화 (생체·거버넌스·품질·보안·연계)
- **생체 트윈 확장(E6)**: cardiac_ap 환자 캘리브(불응기 ERP 캡처)·다장기 0D(호흡 폐역학·신장 약동학 eGFR보정)·실시간 SSE 활력 스트림
- **거버넌스(E7)**: PHI 감사 대시보드(`/audit` 관리자 전용·ATNA/CSV 내보내기·DB 영속)·세션 관리(로그아웃·연장)·프록시 role HMAC 검증
- **품질·CI(E9)**: 커버리지 게이트·Alembic 마이그레이션 라운드트립 검증·E2E 통합 테스트(sqlite·fakeredis 하니스, 외부의존0)·Node24
- **보안 하드닝**: worklist IDOR 차단·FHIR/DICOM 경로 검증·외부 에러 누출 차단·twin-api 외부 비노출 CI 가드 (code-analyzer 점검)
- **HIS 연계(라이브)**: Prometheus 모니터링(A1·`twin_circuit_open` 등 알람)·동의 게이트(A2)·**일반병동 활력 생체 트윈(A3, 온디맨드·동의게이트)**

## v1.1 고도화 (7테마)
- **의료진 워크플로**: 워크리스트(위험×알림 정렬·담당의)·알림 라이프사이클(확인/해소/자동해소)
- **임상 안전**: 적응 가드레일 매트릭스(연령/인종/진단·소아 차단)·연령 게이트
- **Patient-360 심화**: 종단 위험 추세·약물 상호작용·임상 근거 질의
- **신뢰**: Synthea 종단 백테스트(구현 검증)·**CI**(테스트·웹빌드 게이트)
- **RBAC**: HIS launch 토큰 role → 역할별 뷰(의사/간호/관리자)

## 기능 (v1.0)
- **트윈**: 운영(병상37·ICU8·ER·OR5)·기기(PdM)·환자(하이브리드 PHI·AI 위험)·생체(0D Windkessel/FHN + 3D 박동 심장)·영상 AI 판독(PACS+MedGemma)
- **Patient-360**: 환자 앵커 집계 + **검증 위험엔진**(ASCVD PCE·UKPDS56·CKD-EPI, **연령 게이트**) + SBAR 인계 + AI 가이드 + 알림
- **예측/최적화**: What-if DES + ER 인력·병상 증설 최적화(SLA)
- **지식/교육**: 임상 지식 RAG + 조직 KB 업로드(per-user 격리) + 페르소나 가상환자 + Synthea 종단 위험 궤적
- **운영**: Prometheus `/metrics` · 알림(기기·환자·NEWS2·ER) · 모니터링
- **HIS 연동**: launch 토큰 딥링크 + **CDS Hooks**(patient-view 위험 카드) — [docs/integration-his.md](docs/integration-his.md)
- **보안**: HIS launch 토큰 게이트(HMAC·세션 exp) — PHI 접근통제

## 웹 (twin-web)
`/`(대시보드·세션관리) · `/patient/{id}`(Patient-360) · `/3d`(병원 3D) · `/organ`(생체·다장기·ECG·박동심장·라이브) · `/imaging`(영상 AI) · `/knowledge`(지식 RAG) · `/persona`(가상환자) · `/synthea`(종단 궤적) · `/audit`(감사 대시보드·관리자)

## 주요 API
| Method | Endpoint | 설명 |
|--------|----------|------|
| GET | `/health/deps` · `/metrics` | 연동 상태 / Prometheus |
| GET | `/api/v1/twins?type=` · `/{id}/state` | 트윈 목록/상태 |
| GET | `/api/v1/patients/{id}/overview·risk-projection·handoff·assist` | Patient-360·위험·SBAR·AI가이드 |
| POST | `/api/v1/simulations` · `/er-staffing/sweep` · `/organ`(심혈관·심전기·호흡·신장PK) | What-if·인력최적화·다장기 생체 |
| GET | `/api/v1/organ/icu·ecg·ward/{id}·stream` | ICU·ECG·일반병동 활력 트윈·실시간 SSE |
| GET | `/api/v1/imaging/patient/{id}` | 환자 영상(HIS DicomStudy 매핑) |
| POST | `/api/v1/patients/{id}/writeback/risk` | FHIR RiskAssessment write-back(AI-flag·동의게이트) |
| GET | `/smart/launch` · `/smart/callback` | SMART on FHIR EHR launch(PKCE·confidential) [twin-web] |
| GET | `/api/v1/audit/logs·stats·export`(관리자) | PHI 감사 조회·내보내기(ATNA/CSV) |
| GET/POST | `/api/v1/kpi/*` · `/alerts` · `/knowledge/*` · `/synthea/*` · `/imaging/*` | KPI·알림·RAG·종단·영상 |
| GET/POST | `/cds-services` · `/cds-services/twin-patient-view` | CDS Hooks(HMAC) |

## 외부 OSS 연동
설치·통합: **NeuroKit2**(ECG)·**Synthea**(종단 합성). 소비: HIS·PACS·**WeRU.B AI**(MedGemma/RAG). GPU 대기: Pulse·openCARP·SimVascular([docs/HANDOFF.md](docs/HANDOFF.md)).

## 문서 (PDCA)
- Plan `docs/01-plan/` · Design `docs/02-design/` · Analysis `docs/03-analysis/`(갭분석 89~96%) · Report `docs/04-report/`
- 종합 [00-PROJECT-OVERVIEW](docs/00-PROJECT-OVERVIEW.md) · 핸드오프 [HANDOFF](docs/HANDOFF.md) · 아카이브 `docs/archive/`
- **[모델 카탈로그](docs/02-design/model-catalog.md)**(전 모델·점수·엔진 인덱스 — 백서/명세/원 출처 링크·CI 등재 강제) · 임상 알고리즘 [명세](docs/02-design/clinical-algorithm-spec.md)(출처 추적) · **의료진 검토용 [논문집](docs/04-report/clinical-papers/00-index.md)**(도메인별 8편·앱 `/clinical-papers.html`에서 웹/PDF 열람)
