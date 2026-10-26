# 변경 이력 (Changelog)

> Medical Digital Twin PDCA 완료 기록

---

## [v1.20.88] 2026-09-03 — v1.20.87 상세 검토 보완: 허용목록 게이트 부분 열화 + 폴백 스래싱 수정

> 핫픽스(v1.20.87)의 사후 정밀 검토("디테일 검토·수정 보완"). **발견 2급**: ①SMART 허용목록 밖 리소스(MedicationRequest·AllergyIntolerance 403·Encounter 401)가 **/overview(차트 셸 핫패스)·/clinical·SBAR·아바타 페이로드를 전면 502**로 만들고 있었음(약물 1건 실패 = 전체 다운) ②폴백 설계의 **플래그 스래싱**(거부 리소스가 SMART 우선을 해제 → 전 호출 이중 왕복 회귀). 903 passed(+6)·ruff.

- **`_smart_fhir_get` 3상태화**: ("ok"|"denied"[4xx=허용목록 밖]|"unavailable"[미설정·예외·5xx·서킷]) — **denied는 SMART 우선 플래그를 깨지 않음**(스래싱 방지·해제는 채널 불능만) + 거부 리소스 TTL 캐시(300s·이중 왕복 생략·HIS 확장 시 자동 재탐지) + 서킷브레이커/거부 메모 통합(smart_fhir_search와 대칭).
- **부분 열화(전면 502 방지)**: `/clinical` 약물·알레르기 best-effort(빈 목록+`fetchErrors` 표면화 — 빈 목록≠접근 불가 구분) · `/overview` 카운트 best-effort(None≠0) · SBAR `_clinical_summary`·아바타 `_physio_payload` 약물 best-effort. 진단·환자·검사는 필수 유지(fail-safe).
- **`/drug-check` 오표시 수정**: 약물 목록 4xx(권한 게이트)는 "일시 오류·재시도"(502) 대신 **게이트 명시 200**("HIS 확장 대기·일시 오류 아님") — 비 4xx 장애는 기존 502 유지(오분류 방지).
- **HANDOFF 갱신**: 선결 A 해소(FHIR 정본=SMART 전환 완료) + 신규 게이트(SMART 허용목록 3종·HIS 요청 발신) 등재.

---

## [v1.20.87] 2026-09-03 — 핫픽스: HIS 레거시 FHIR 403 → SMART Backend Services 폴백/전환

> prod 라이브 장애 대응. 브라우저 실사용 검증(SMART launch 왕복) 중 위험카드 전면 "일시 오류" 발견 → 원인: **HIS 역할 게이트가 서비스계정(READ)의 /fhir/R4/*를 403 거부**(HIS 확인: 8-27 커밋 828fcd42의 의도된 게이트 — staffRoles=[DOCTOR·NURSE·PHARMACIST·ADMIN]·감사 모델상 외부 시스템은 SmartAccessLog가 정본이라 READ 추가 비권장, **SMART Backend Services 전환이 정본**). 즉 **레거시 FHIR 경로는 8-27부터 조용히 죽어 있었고 실사용 검증에서야 포착**. HIS 세션 교차 확인 완료. 897 passed(+3)·ruff.

- **`clients/his.py`**: `_fhir_get` 신설 — 레거시 Bearer 401/403 시 **SMART 채널(system/*.read·his_fhir_public_base)로 폴백**, 성공하면 세션 수명 동안 SMART 우선(매 호출 이중 왕복 방지), SMART가 죽으면 플래그 해제·레거시 복귀(**양방향 생존**). 폴백에도 요청스코프 메모·P0 계측 동일 적용. SMART 미설정 시 기존대로 오류 표면화(무언 성공 금지).
- ★교훈(v1.20.70 동형 재현): **상대(HIS)의 인가 정책 변경은 우리 쪽에서 조용히 죽는다** — fail-closed/오류 격리 UI(U2 CardError)는 작동했지만 알아챈 것은 실사용 검증이었다. 종단 실사용 스모크의 가치 실증.

---

## [v1.20.86] 2026-09-03 — 최상위 문서 갱신(v1.20.81~85 아크) — 드리프트 가드 발화 대응

> v1.20.85 릴리즈에서 `check_doc_version_drift`가 설계대로 발화(최상위 3문서 v1.20.79 → 코드 v1.20.85 = 패치 6 > 예산 5). v1.20.80 선례대로 즉시 갱신 릴리즈. **가드의 첫 실전 발화 — 구조가 작동함을 실증.**

- OVERVIEW: 정밀 리뷰·5차 확장 결선 아크(v1.20.81~86) 요약 + 교훈 3건(계수 게이트 오픈소스 재확인·모듈 헤더 stale·엔드포인트 내부 호출 명시 None) 반영.
- TECH-FOUNDATIONS: 추가분에 PREVENT UACR/full·GBS·BISAP 편입. HANDOFF: 버전 갱신(#8 해제는 v1.20.82에서 기반영).

---

## [v1.20.85] 2026-09-03 — 신규 도메인: 급성 췌장염 — BISAP 결선(5차 검색 잔여 후보 소진)

> 5차 검색의 마지막 무의존 후보. 894 passed(+5)·ruff·vitest 80·tsc·next build·카탈로그 게이트 그린.

- **`risk/pancreatitis.py`**: Wu *Gut* 2008 전사(각 1점·max 5 — BUN>25·의식변화 GCS<15·**SIRS≥2**[ACCP/SCCM 4기준 자동 판정 `sirs_count`]·나이>60·흉수). 해석은 검증 코호트 요약만 전사(**<2점 <1% · ≥3점 5–20%** — 미확증 세부 수치 비전사). 결측=미충족·미평가로 표면화(missingInputs·sirsEvaluated).
- **`/pancreatitis-risk`**: BUN·WBC 검사 + 활력 3항목(동의 게이트) + **의식=HIS GCS/ACVPU SMART 소싱**(CURB-65 경로 재사용) + 흉수 문제목록 감지(영상 확인 권고) + SIRS 직접판정/전 항목 오버라이드.
- **오염 방지 확장**: `wbc`/`leukocyte` 분석물질 — **요 백혈구 에스터라제·urine 배제**(+wbc 단어경계). 테스트로 고정(요 에스터라제 500이 WBC로 오인되는 클래스).
- **번들 10종**·소화기 존에 카드 병치·근거 토글 bisap·스펙 **§8.2**(§8을 "소화기(출혈·췌장염)"로)·논문집 **09-pancreatitis**(재빌드)·매뉴얼·카탈로그 행.
- **5차 검색 후보 소진**: PREVENT UACR(82)·MELD3.0(기구현 확인)·GBS(83)·BISAP(85) 전건 종결.

---

## [v1.20.84] 2026-09-03 — 리뷰 잔여 정리 트랙: 중복 제거·데드코드·핫패스·SMART 강등

> v1.20.81 리뷰의 확정 cleanup findings + 델타 감사 낮음 1건. **전건 behavior-preserving**(889 passed 무회귀·ruff).

- **`risk/_util.py` 신설**: `clamp_pct`(계산기 5종 복붙 클램프 통일 — PCE·UKPDS·PREVENT·K-CVD·SCORE2-AP) + `MGDL_TO_MMOL`(PREVENT·SCORE2-AP 이중 정의 통일). 언더스코어 명명(모델 아님 — 카탈로그 비대상).
- **데드코드 제거**: `microalbumin_to_proteinuria`(프로덕션 미사용 — KDIGO 범주화 정본은 `clinical.albuminuria_stage`) · SCORE2-AP 상시-거짓 변수집합 가드(드리프트는 KeyError로 시끄럽게).
- **liver.py**: MELD-Na/3.0 중복 밴딩 → `_meld_band` 통일 · `_meld_mortality_pct` 도달불가 폴백 정리.
- **핫패스**: `trajectory.patient_trajectories`(worklist·overview 등 4곳 경유) 풀 ORM 하이드레이션 → 3컬럼 select.
- **SMART 보조 소싱 강등**(`_smart_search_safe`·6개 호출부): 채널 실패(네트워크·서킷)가 카드 엔드포인트 500으로 표면화되던 것 → 빈 Bundle 강등(자동감지 없이 진행 — SMART는 정밀화 보조·전제조건 아님, env 미설정 강등과 동일 의미론).
- **보류 기록**: `harrell_c` O(n²)는 이미 numpy 벡터화·오프라인 경로·실데이터 게이트라 규모 도래 시 재평가 · NEWS2 완결성 추적(7중 5)은 전 호출부가 보정하는 잠재 결함으로 유지.

---

## [v1.20.83] 2026-09-03 — 신규 도메인: 소화기 출혈 — Glasgow-Blatchford(GBS) 결선

> 5차 확장 검색(플레이북 4번 "미커버 도메인 공표점수")의 검사값-자동계산형 후보를 전 스택 결선(v1.20.73 PE 중증도 선례). 889 passed(+7)·ruff·vitest 80·tsc·next build·카탈로그 CI 게이트 발화→등재 확인.

- **`risk/gi_bleed.py`**: Blatchford *Lancet* 2000 배점 전사(요소 mmol/L 4밴드·**Hb 성별특이 밴드**·SBP 3밴드·이진 5항, max 23) — 밴드 경계 테스트로 전사 고정. **BUN(mg/dL)→urea ×0.357** 환산 내장. 저위험 컷오프 **0–1=외래 가능**(Stanley *BMJ* 2017 다기관 검증·NICE CG141). 성별 미상=미산출(침묵 폴백 금지)·비양수=미산출.
- **`/gi-bleed-risk`**: BUN·Hb 검사 자동 + 활력(SBP/맥박·동의 게이트) + 문제목록 자동감지 4종(간질환·심부전[CHF 키워드 재사용]·흑색변·실신) + 임상 오버라이드. 결측=0 처리 과소평가를 missingInputs로 표면화.
- **★오염 방지 확장(v1.20.15 교훈)**: `hemoglobin`/`hb` 분석물질 신설에 따라 **HbA1c("hemoglobin a1c"·glycated)·적혈구지수(MCH/MCHC "corpuscular") 배제** + `hb` 단어경계 등재 — HbA1c 7.5가 Hb로 오인되면 6점(<10) 오산출되는 클래스를 테스트로 고정.
- **번들 9종**: `/risk-cards`에 giBleed 편입(명시 None·부분 degrade 격리) — 신체지도에 "소화기" 존 추가·`GiBleedCard`(프리로드/폴백·U1 임상 입력 9필드·근거 토글).
- **문서 동반(카탈로그 CI 강제 실증)**: model-catalog 행·스펙 **§8 신설**(HIS 소싱→§9·거버넌스→§10 재번호)·논문집 **08-gi-bleed**(build.py 재빌드·8카드→9카드 앵커)·근거 토글 giBleed·매뉴얼 도메인 행.

---

## [v1.20.82] 2026-09-03 — PREVENT base+UACR·full 모델 결선(#8 계수 게이트 해제)

> 5차 확장 검색의 게이트 역전 발견을 당일 결선: "Khan 2023 supplement 미전사"로 보류했던 PREVENT UACR 위험식 계수가 **오픈소스에 공개돼 있었다**(PooledCohort `coefs_prevent.xlsx` acr/full 시트 · CRAN `preventr` 0.12.0 MIT도 동일 구현 — SCORE2-AP CRAN 여성계수와 동일 패턴). 882 passed(+5)·ruff·vitest 80·tsc.

- **계수**: acr_10/30·full_10/30 시트에서 **프로그램 추출**(openpyxl·손전사 금지·acr 시트의 비사용 변수 0 확인 후 제외). ascvd/cvd/hf × 10/30년 × 성별.
- **검증(worked example 재현 게이트)**: PooledCohort testthat = **Khan supplement S12** 전사본 — base+UACR 4건(10년 ASCVD 9.94/10.97%·CVD·HF·30년)·full(sdi=8) 4건·**SDI 결측 케이스 2건**(한국 상시 경로) **10/10 정확 재현**, `test_prevent_uacr.py` 고정.
- **모델 선택(preventr 정합)**: add-on 2개↑(HbA1c·ACR·SDI) → full(결측 지표 내장) / ACR만 → base+UACR / HbA1c만 → 기존 / `preventModel` 라벨(PREVENT+UACR·PREVENT-full). ACR≤0(데이터 오류)은 무시. SDI 단독은 미구현(한국 부재).
- **★참조 구현 정합 채택**: ASCVD·여성·SDI 결측 시 **십분위 1 대입**(공식 AHA 온라인 계산기 동작·PooledCohort 작성자도 "계산기 버그?" 주석) — 외부 재현 가능성(공식 계산기=검증 앵커)을 위해 동일 동작 채택·주석 명시.
- **배선**: `project()`가 #8 사전배선 ACR(직접 ACR 또는 마이크로알부민+요Cr 산출)을 PREVENT에 자동 전달 — HIS가 요크레아티닌/직접 ACR을 노출하면 즉시 위험 정밀화. HANDOFF #8·거버넌스 게이트 목록·근거 토글·모듈 헤더 갱신.

---

## [v1.20.81] 2026-09-03 — 위험엔진 정밀 리뷰 확정 결함 10건 수정 + 병행 시스템 감사 하드닝 2건

> `/code-review high`(8각 분석·검증 통과 findings)로 `twin/risk` 전 모듈 결함 발굴 + 병행 v1.20.69→80 델타 전체 감사(치명 0·중간 3·낮음 9). 877 passed(+10)·ruff·vitest 80(+1)·tsc.

- **① afib HAS-BLED 자동인자 상시 유실(임상 영향 최대)**: `afib_risk`가 `risk_projection()`을 직접 호출하며 FastAPI `Query(None)` **센티널 객체**가 override로 유입 → TypeError가 bare except에 삼켜져 조절안된 HTN(SBP>160)·비정상 신기능(eGFR<30) 자동인자가 **항상 소실**(SBP 175·eGFR 22 환자가 HAS-BLED 4→2로 과소). 명시 None 전달로 수정 + 결선 회귀 테스트.
- **② what-if 델타 오염**: `project()` inputs 에코가 bmi·TG·요단백·treated_bp/lipid·smoker_known·acr 누락 → `whatif()` 재투영 시 기본값 회귀(BP 개입 델타에 유령 BMI 35→30 강하 혼입 = 치료효과 과대). 전 입력 에코로 수정.
- **③ eGFR 침묵 남성 폴백**: CKD-EPI만 성별 불명 시 남성 계수 적용(타 계산기는 전부 normalize_sex 거부) → eGFR 과대(G3a→G2)로 하류(PREVENT 입력·KDIGO·HAS-BLED) 왜곡. normalize_sex 정책 통일(불명→None).
- **④ PCE 음수 정의역 500**: 오염 검사값(음수)이 truthy 통과 → `math.log` ValueError 무방어 전파로 `/risk-projection`·CDS 훅 전체 다운. `<=0→None` 가드(형제 모듈 정합).
- **⑤ Child-Pugh 미인식 등급 무언 강등**: 비표준 등급 문자열 → 1점(none) 침묵 처리(C 12점→B 8점 급 과소). `tense=3` 등재 + `unrecognizedGrades` 표면화·경고 표기.
- **⑥ PREVENT 30년식 연령 외삽**: 공표 유효범위 30–59세(Khan Circulation 2024)인데 60–79세에도 산출. 호라이즌별 게이트 신설 + 매뉴얼 표기.
- **⑦ UKPDS 56 유병기간 항 누락**: 원식 연령 항=진단시점 연령·연간 위험 d^T 증가인데 T=0 고정(장기 유병 과소·10년 유병 ~1.2×). `dm_duration_years` 파라미터 신설(미제공 시 기존 동작 + docstring에 과소추정 방향 명시 — HIS 진단시점 부재 데이터 게이트).
- **⑧ 임신 적응 게이트 데드코드 결선**: `applicability`의 pregnant 규칙을 아무도 안 넘겨 임산부에 ASCVD% 그대로 표시되던 것 → 가임연령 여성만 문제목록 1회 조회(Z33/Z34/임신 키워드·best-effort)로 감지, 임신 시 CVD 모델군 미산출+표준 사유 표기.
- **⑨ trend 24h 윈도 허위 표기**: 60개 상태(수 주치) 전체 회귀하며 `windowHours:24` 스탬프(급성 악화 희석). 궤적 적합을 설정 윈도 내 포인트로 제한(표시 시계열은 유지).
- **⑩ CDS 카드 None 보간**: `"ASCVD None%"` 문자열이 HIS 차트로 발송되던 것 → 미산출 지표 제외 조립.
- **부수 정합**: K-CVD/SCORE2-AP의 불필요한 PCE 결과 게이트 제거(자체 가드 완비) · `sbp=0` falsy 대체 제거(데이터 오류는 미산출로) · meld3 호출부 normalize_sex 통일 · **liver.py stale 문서 정정**(MELD 3.0은 기구현인데 헤더가 "MELD-Na뿐" 주장 — 5차 확장 검색이 기구현을 신규로 오인한 원인).
- **병행 델타 감사 하드닝(중간 2건)**: `smart.ts` id_token **iss·aud·exp 클레임 부재 시 거부**(기존 "있을 때만 대조" — 동일 HIS 키 서명 타 용도 토큰의 만료 없는 세션 벡터 봉쇄·RS256/JWKS 계약 불변) + `check_regulatory_docs` 모델 카탈로그 **단어경계 매칭**(신규 `severity.py`가 기등재 `pe_severity.py` 부분문자열로 통과하는 가짜 음성 봉쇄). 잔여 중간 1건=prod self-hosted CI 구조 리스크(조직 결정·기록).

---

## [v1.20.80] 2026-08-26 — 최상위 문서 갱신 + 문서 드리프트 CI 가드(구조적 재발 방지)

> 릴리즈 문서 정합 사이클. **발견**: 기존 stale 체커는 버전을 README·changelog에만 강제해, OVERVIEW·TECH가 **11개 릴리즈**(v1.20.68→79), HANDOFF가 9개(v1.20.70→79) 뒤처진 채 "최종 갱신"을 주장하고 있었다. 867 passed·ruff·vitest 79·문서 체커 자기검증 12/12.

- **문서 갱신**: `00-PROJECT-OVERVIEW`(v1.20.73~79 아크 요약 — PE 중증도 도메인·모델 카탈로그+CI 강제·근거 토글 세밀화·성능 UX 트랙 완주[HIS 39→16콜]·잔여 완결성 종결 + 교훈 3건) · `00-TECH-FOUNDATIONS`(버전 + 모델 카탈로그 링크 상단 노출 + 추가분에 PE 중증도·telemetry 편입) · `HANDOFF`(버전 · Cerno 회신 **전달 완료** 반영 · **SMART 종단 왕복 1회 확증**을 대기 항목으로 명시 등재).
- **`check_doc_version_drift` 신설(CI 게이트)**: 최상위 3문서의 헤더 `갱신 … vX.Y.Z`를 코드 `__version__`과 대조 — **드리프트 예산 패치 5개**(매 릴리즈 갱신 강제는 과하므로), 초과하거나 **마이너 상승 시 red**. 종단 검증(HANDOFF를 v1.20.70으로 되돌려 실제 발화 확인 후 복구) + 자기검증 4건(파싱·11패치 탐지·예산 내 통과·마이너 상승).
- **교훈**: 문서 stale 방지 장치도 **적용 범위가 곧 사각**이다 — 체커가 있어도 대상에서 빠진 문서는 조용히 뒤처진다(v1.20.72 "안전 게이트가 조용히 꺼진다"와 동형).

---

## [v1.20.79] 2026-08-26 — 잔여 완결성 종결: SBOM 누락 등재 · 오염 경계 테스트 · 매뉴얼 정합 · Cerno 회신 전달

> [enhancement-plan-2026-07](../01-plan/enhancement-plan-2026-07.md) 잔여 항목을 코드 대조 감사 후 종결(§상태 감사 신설). 867 passed(+4)·ruff·tsc·vitest 79·next build ok.

- **C1 SBOM — 실제 누락 발견·수정**: `fhir_core==1.1.10`은 requirements.txt **직접 핀**(v1.20.72 안전 게이트 근본 해소)인데 **`sbom.cyclonedx.json`에 컴포넌트가 빠져 있었다**(문서 본문만 언급). 등재(19→**20 컴포넌트**·BSD-3-Clause·PURL) + `metadata.timestamp`/도구 설명 갱신 + sbom.md 개수(19→20)·범위 문구("전이 의존 원칙 미포함, **명시 핀은 예외 포함**") 정합. 공급망 산출물과 실제 핀의 불일치 해소.
- **B2 오염 방지 경계 테스트**(`tests/test_analyte_matching.py` 신설·+4): 단어경계(HDL↔VLDL/비-HDL·AST↔gastrin·TG↔TgAb·ALT↔blast)·배제 맵(총빌리루빈↔직접/간접·혈청Na↔요Na·알부민↔마이크로알부민/ACR)·`_obs_value` 오염 후보 스킵·`_serum_cr_obs`(요Cr·청소율·ACR 배제)를 헬퍼 단위로 회귀 고정 — 신규 분석물질 추가 시 조기 검출(v1.20.15 교훈 코드화).
- **C3 매뉴얼 정합**: `/manual` 위험모델 해설표에 **PE 중증도 행 누락** 발견·추가(PESI·sPESI·임상분류 A–E / Aujesky 2005·Jiménez 2010·AHA/ACC 2026).
- **Cerno 회신 전달 완료**(미결 후속 ②): `cerno/18_twin_SMART_회신.md`로 전달 + **전달 시점 추기** — 확인 결과 Cerno는 v0.1.0부터 RS256/JWKS 전용이라 원 "부탁"(HS256 폴백 제거)은 이미 충족 → 기록 정합 목적으로 전환하고, 트윈 대칭키 스윕 결과(잔여는 폐쇄 채널 HMAC뿐)와 subject 주입 재현 실패 결론을 공유.
- **계획서 상태 감사**: A1~A4·B1·B3·C2·D2 완료 확인, **D3(백엔드 dedup)는 판정 역전 기록**(당시 "충분·미착수" → P0 실측이 근거를 뒤집어 v1.20.77~78 구현). 잔여 무의존 항목 **0**(D1만 HIS 게이트로 보류).

---

## [v1.20.78] 2026-08-26 — 성능·UX 강화 4차(트랙 완결): P1b A/B 채택 → 프론트 번들 전환

> **A/B 실측(prod v1.20.77·실환자): 번들 = HIS 7콜 vs 개별 병렬4 = 30콜(77%↓) · 지연 동급(332~786 vs 416~597ms) → 채택**(B1 교훈 비상충 — 총량 목적·지연 비악화 실측). 863 passed·ruff·tsc·vitest 79·next build ok.

- **RiskTab 번들 프리로드**: `/risk-cards` 1회 호출로 8카드 데이터 공급 — 로딩 중 카드 렌더 보류(개별 fetch 조기 발사 방지), **번들 실패 시 개별 fetch 자동 폴백**(스트랭글러 안전망), 카드별 번들 섹션 null(부분 실패)도 개별 폴백.
- **카드 `preloaded` 소비**: 8카드에 prop 신설 — 프리로드 표시하되 **임상 입력(✎) 적용·재시도 시 개별 엔드포인트 재조회**(U1 오버라이드 경로 불변).
- **효과**: 위험탭 오픈 HIS 30→7콜 · 차트 전체(셸 포함) 39→16콜. U3(뷰포트 우선 로딩)은 단일 로드로 **자연 해소 — 종결**. **perf-ux-enhancement 트랙 전 항목 완료**(P0~P3·U1~U4).

---

## [v1.20.77] 2026-08-26 — 성능·UX 강화 3차: P1b 위험카드 번들 + HIS 요청스코프 메모 (A/B 대상)

> [perf-ux-enhancement.plan](../01-plan/features/perf-ux-enhancement.plan.md) §P1b. **prod 실측 확정**(P0 계측·v1.20.76 배포 후): 차트 1회 오픈 = **HIS 39콜**(위험탭 카드 8종만 30콜·직렬 합 ~914ms). 863 passed(+5)·ruff·tsc·vitest 79·next build ok.

- **`HISClient` 요청스코프 메모 `request_memo()`**: contextvar 기반 — with 블록(요청 수명) 안에서 동일 HIS GET/SMART read를 1회로 중복 제거. **PHI 경계**: 요청 간 공유/저장 없음(블록 종료 즉시 소멸 — PHI 캐싱 금지의 '저장' 아님·limitedFetch/keep-mounted와 동일 허용 클래스). 메모 히트는 P0 계측(HIS 호출수) 미집계 — 실 호출만 카운트.
- **`GET /patients/{id}/risk-cards`**(신규·스트랭글러): 위험 카드 8종(afib·inpatient·caprini·pneumonia·pe·peSeverity·dvt·liver)을 **기존 엔드포인트 함수 그대로** 메모 안에서 호출해 일괄 반환 — 계산 로직 중복 0·자동감지/감사 동일. 카드별 실패는 해당 섹션 null+`meta.errors` 격리(부분 degrade). 임상 입력 오버라이드는 개별 카드 엔드포인트 유지(프론트 전환은 **A/B 실측 게이트** 통과 시에만 — B1 교훈 준수).
- 테스트 +5: 메모 중복 제거·계측 정합(히트 미집계)·무메모 무회귀·with 수명 종료·번들 8섹션/카드 격리.

---

## [v1.20.76] 2026-08-26 — 성능·UX 강화 2차: U1 임상 입력 전 카드 완결 + U2 동의 배너 + P3 번들 분리

> [perf-ux-enhancement.plan](../01-plan/features/perf-ux-enhancement.plan.md) 실행 2차. 858 passed·ruff·tsc·vitest 79(+1)·next build ok.

- **U1 2차 — 8개 위험 카드 전부 임상 입력 완결**: `ClinicalInputs`에 **`choice` 타입**(Child-Pugh 복수 none/slight/moderate·간성뇌증 none/grade1-2/grade3-4 등급 select)과 **`csv` 필드**(Caprini `factors` — 백엔드 자동감지∪입력 합집합이라 '예'만 표현·추가 전용) 확장. **AfibRiskCard**(CHA₂DS₂-VASc·HAS-BLED 10 인자)·**InpatientRiskCard**(Padua 거동/외상/호르몬/BMI + AWOL 인지 3항)·**CapriniRiskCard**(BMI + 1/2/3/5점 인자 21종 체크)·**LiverRiskCard**(AST/ALT/혈소판/빌리루빈/INR/Na/알부민 + 등급 2 + 주2회 투석) 배선 — v1.20.75의 4카드와 합쳐 **전 위험 카드에서 자동감지 값을 임상의가 화면에서 정정 가능**("이번 조회에만 적용·미저장"). CardError(U4)도 전 카드 적용.
- **U2**: 존별 위험 요약 보드는 기존 ZoneNav+BodyMap(v1.20.27~28)이 충족함을 확인(중복 구현 회피). 잔여인 **활력 동의 일괄 배너** 신설 — 셸 early-warning `consent_required` 신호를 RiskTab 상단 1회 배너로(카드별 반복 안내 보완·✎ 임상 입력 대안 안내).
- **P3**: ImagingTab·TrendTab·CdsTab **dynamic import**(탭 진입 시 로드·Skeleton) — 차트 초기 번들 축소(TwinVizTab 패턴 확대).
- 테스트: buildQuery csv 그룹핑(+1).

---

## [v1.20.75] 2026-08-26 — 성능·UX 강화 1차: P0 계측 + P2 keep-mounted + U1 임상 입력 + U4 실패 가시화

> [perf-ux-enhancement.plan](../01-plan/features/perf-ux-enhancement.plan.md) 실행 1차(측정 우선 원칙). 858 passed(+4)·ruff·tsc·vitest 78(+4)·next build ok.

- **P0 요청 계측(신규 `twin/telemetry.py`)**: ASGI 미들웨어가 **라우트 템플릿 단위**(환자 ID 미포함 — PHI 경계 테스트 고정) 지연 p50/p95(최근 200 표본)·요청당 **HIS 논리 호출 수**(contextvar·`HISClient._authed_get`+`smart_fhir_search` 훅·워커는 자연 제외)를 집계 → `/metrics`에 `twin_http_requests_total`·`twin_http_request_duration_ms{quantile}`·`twin_http_his_calls_total` 노출 + 응답 헤더 `X-Twin-Duration-Ms`/`X-Twin-His-Calls`. 이후 P1b(위험카드 번들 A/B)·P2 효과의 실측 기반.
- **P2 차트 탭 keep-mounted**: 12탭 조건부 렌더(재방문마다 전체 refetch)를 **방문 탭 마운트 유지(display:none)**로 전환 — 탭 재방문 refetch 0(HIS 호출·지연 절감). 셸 "조회 HH:MM" 배지 + **↻ 갱신**(방문 탭 상태 초기화·명시적 재조회). 세션 메모리 상태 유지 = PHI 저장 아님(limitedFetch와 동일 허용 클래스).
- **U1 임상 입력 1차(신규 `ClinicalInputs`)**: 백엔드 오버라이드 query를 화면 폼으로 — bool 3상태(자동/예/아니오)·수치 입력·자동감지값 표시·**"이번 조회에만 적용·기록 저장 아님"** 마이크로카피. **PeSeverityCard(17필드: 혈역학 D/E·트로포닌·RV·증상·병력·활력)·PeRiskCard(7)·DvtRiskCard(10)·PneumoniaRiskCard(6)** 배선 → C 서브분류·D/E 감별 등 "입력 필요" 상태를 임상의가 화면에서 해소 가능.
- **U4 실패 카드 가시화(신규 `CardError`)**: 오류 시 카드가 조용히 사라지던 것(null 렌더)을 "일시 혼잡+재시도" 카드로 대체(위 4카드).
- 테스트: telemetry 4(집계·no-op·템플릿 전용 라벨·metrics 노출) + ClinicalInputs 4(buildQuery·3상태→query·초기화·배지).

---

## [v1.20.74] 2026-08-26 — 근거 토글 전면 세밀화: 변수·밴드·적용/한계 + 주요 논문 링크(사용자 요구)

> 위험 카드 ⓘ "근거·계산식·출처"를 한 줄 요약에서 **구조화 상세**로 격상 + **논문별 완전 인용·클릭 링크** 기능 신설. 854 passed·ruff·tsc·**vitest 74(+2)**·next build ok.

- **`lib/riskEvidence.ts` 전면 재작성(25 항목)**: `Evidence`에 `items`(변수·가점 행 단위)·`bands`(등급/사망률/CI 행 단위)·`apply`(적용 대상·fail-safe·한계)·**`refs`(주요 논문 완전 인용 + URL)** 필드 신설. 전 항목을 **코드(twin/risk/*.py) 전사값과 대조**해 세밀화 — 예: CHA₂DS₂-VASc Friberg 연간위험 전 점수표(0.2~12.2%/년), Caprini 1/2/3/5점 인자 전 목록, NEWS2 7파라미터 룩업 표 전행, sPESI 사망률 95% CI(1.0%[0.0–2.1]/10.9%[8.5–13.2]·RIETE 검증), CKD-EPI 2021 전체 수식(142·κ·α·0.9938^age), K-CVD 수식·상호작용·요단백 서수, MELD-Na 경계 처리.
- **URL 정책(날조 금지)**: 검증된 직링크(AHA/JACC 2026 PE·MDCalc PESI·PMC K-CVD·PooledCohort·CRAN·KDIGO·DOI ehab309)만 직접, 그 외 논문은 **PubMed 검색 링크** — 추측 슬러그 금지. 테스트로 강제(refs 필수·https 검사).
- **`EvidenceDetails` 렌더러**: 계산식/해석 아래 변수·밴드 서브행, 적용 행, 출처를 논문별 클릭 링크(↗) 목록으로. 논문집 딥링크 유지.
- **부수 발견·정정**: `liver.py` docstring 인용 오류(Kamath **NEJM** 2001 → **Hepatology** 2001 — MELD 원 논문 저널 오기). PREVENT 원 논문 연도 표기를 코드 정본과 일치(Circulation 2024) · SCORE2-AP 제목 연도 2025(재보정) 정정.
- 테스트: EvidenceDetails 5건(핵심 13키 refs 필수·URL https 검사·상세 렌더·딥링크·미렌더) — vitest 74.

---

## [v1.20.73] 2026-08-26 — 공표 점수 확장: PE 중증도(PESI·sPESI·2026 AHA/ACC A–E) + 모델 카탈로그(CI 등재 강제)

> 신규 이론·모델 서베이(2026-08-26)에서 발굴한 **2026 AHA/ACC 급성 PE 가이드라인 신분류**(첫 미국 통합판·2026-02·massive/submassive 폐기) 결선 — Wells(진단)→PESI/sPESI(중증도)→Category A–E(처분)로 PE 경로 완결. + **전 모델 인덱스 `model-catalog.md`**(백서/명세/원 출처 링크)와 **CI 등재 강제**(신규 모듈 문서화 누락 시 red). 854 passed·ruff·tsc·vitest 72·next build ok.

- **`risk/pe_severity.py`**(신규): **PESI**(Aujesky AJRCCM 2005 — 11변수 가중 합·등급 I–V·30일 사망률 MDCalc 범위) · **sPESI**(Jiménez Arch Intern Med 2010 — 6항목 각 1점·0=저 1.0%/≥1=고 10.9%) · **`pe_category`**(2026 AHA/ACC Circulation — A 무증상/B 저중증/C 고중증[C1–C3 트로포닌·RV]/D 초기 심폐부전[D1–D2]/E 심폐부전[E1–E2]/호흡 수식어 R). 권위 출처 전사·worked example(300점 V) 재현·fail-safe: 결측 활력 0 처리+missingInputs 표면화 · 중증도 미상→분류 None · **C1은 트로포닌·RV 둘 다 평가·음성일 때만**(미상 포함 시 서브 미정 — 과소분류 방지).
- **`/patients/{id}/pe-severity`**(신규): 나이·성별·문제목록(암·심부전·만성폐 `_PESI_LUNG_KW`)·의식(HIS GCS/ACVPU+문제목록)·활력(HR/SBP/RR/체온/SpO2·twin_vitals 동의 게이트) 자동+오버라이드. 혈역학(D/E)·트로포닌·RV·증상=임상 입력(query·자동 추정 금지). SBP<90 관측 시 `hypotensionUnclassified`로 D/E 감별 입력 요구 표면화. 온디맨드·미저장·감사.
- **웹**: 위험평가 탭 `PeSeverityCard`(sPESI 밴드·PESI 등급·Category 라벨+처분·자동감지·결측/동의 안내). `EvidenceDetails`에 **논문집 링크 노출**(`/clinical-papers.html#sec-…` — 카드마다 백서·참고문헌 클릭 진입, 기존 8개 카드 앵커 배선).
- **모델 문서화 체계(사용자 요구 반영)**: **`docs/02-design/model-catalog.md` 신설** — 전 모델·점수·엔진·AI 경로의 설명·구성·정본 문서(스펙 §·논문집·POC·SOUP)·원 출처 링크 인덱스. `check_regulatory_docs.py`에 **등재 강제 규칙 신설**(`twin/risk/*.py`·`twin/sim/*.py` 전 모듈이 카탈로그 미등재면 CI red — "작업할 때마다 문서 갱신"의 구조화)+selftest 3건. 스펙 §4.5–4.7·논문집 04-vte(PESI/sPESI·A–E 2편 추가·HTML 재빌드)·거버넌스 §1·README 갱신.
- 테스트 +10(pe_severity 모듈 8 + 엔드포인트 자동소싱·동의/오버라이드 2).

---

## [v1.20.72] 2026-07-30 — 🔒 FHIR 검증기 무력화 근본 원인 — 전이 의존 `fhir_core` 명시 핀

> v1.20.71에서 넣은 진단이 **한 번의 CI 실행으로 원인을 특정**했다. 추측이 아니라 러너가 직접 말했다.

```
WARNING twin:writeback.py:58 fhir.resources 미탑재 — FHIR 구조검증 생략:
  cannot import name 'SLOTS' from 'annotated_types'
```

**근본 원인 — 안전 게이트를 구성하는 SOUP의 전이 의존이 핀되지 않았다**:
- `fhir.resources==8.3.0`이 **`fhir_core`를 핀하지 않는다** → 환경마다 다른 버전으로 해소된다(로컬 1.1.10 / CI 러너 1.1.9).
- `fhir_core 1.1.9`는 `from annotated_types import SLOTS`를 하는데 **`annotated_types 0.8.0`이 `SLOTS`를 제거**했다 → `ImportError`.
- `_validate_fhir`은 ImportError를 **soft-skip**한다(의도된 설계·SOUP-20) → **안전 게이트가 로그 경고만 남기고 조용히 꺼진다**. 그래서 실패 메시지가 `DID NOT RAISE`라는 엉뚱한 모습으로 나타났다.
- **재현 확인**: `fhir_core==1.1.9` + `annotated_types 0.8.0` → `ImportError` 동일 재현 / `1.1.10`(SLOTS 자체 정의) → 정상.

**수정**: `requirements.txt`에 **`fhir_core==1.1.10` 명시 핀**. fresh py3.12 설치로 검증(IMPORT OK·malformed `ValidationError` 차단 동작). SOUP-20 명세에 전이 의존 핀 근거·교훈 기록.

> **교훈**: **안전 게이트를 구성하는 SOUP의 전이 의존은 상위 패키지가 핀하지 않으면 직접 핀한다.** 특히 fail-open(soft-skip) 설계와 결합하면 무력화가 조용해서, 게이트가 꺼진 채로 초록 신호가 나올 수 있다. v1.20.71에서 넣은 `/health/deps.meta.fhirValidator`와 진단 테스트는 그대로 유지 — 다음에 같은 일이 나면 첫 줄에서 잡힌다.

**프로덕션**: 재배포로 핀 적용(직전 프로덕션은 검증기 정상 동작 실측 확인됨 — 라이브 무력화는 없었다).

---

## [v1.20.71] 2026-07-30 — 🔧 CI RED 복구(9일째) + FHIR 검증기 무력화 관측

> main CI가 v1.20.69(2026-07-21)부터 실패 중이었다. 3잡이 각각 다른 이유로 깨져 있었고, 그중 하나는 **안전 게이트가 조용히 무력화된 정황**이었다.

**① trivy 설치 실패**(러너 전환 부작용): 자체호스트 러너는 `/usr/local/bin` 쓰기 권한이 없다(`install: Permission denied`). → `$RUNNER_TEMP/bin`에 설치 후 `$GITHUB_PATH` 등록.

**② pip-audit 게이트 red**: `setuptools 81.0.0` **PYSEC-2026-3447 / CVE-2026-59890**(83.0.0에서 수정). 평가 결과 **트윈 해당성 없음** — 벡터가 *sdist 빌드 시 macOS APFS/HFS+의 NFD 파일명이 `MANIFEST.in` NFC 제외 규칙을 우회*하는 것인데, 트윈은 sdist를 만들지 않고 배포는 Linux 컨테이너의 핀 휠 설치다. 게다가 **`neurokit2==0.2.13`(최신)이 `setuptools<82.0.0`을 하드 선언**해 83 상향은 업스트림 상한에 막힌다. → 문서화 수용(`--ignore-vuln`), 근거·**재평가 트리거(neurokit2 상한 완화)**를 `dependency-cve-audit.analysis.md §3.3`에 기록.

**③ `test_writeback.py` 2건 실패 — 원인 미확정, 진단 가능하게 전환**: `_validate_fhir`이 malformed 리소스를 막지 않았다(`DID NOT RAISE` + 후속 `NoneType.status_code`= POST까지 진행). 두 경로 모두 **검증이 일어나지 않았음**을 뜻한다.
- **프로덕션은 정상 확인**(실측): `twin-api` py3.12·`fhir.resources 8.3.0`·`fhir_core 1.1.9` → IMPORT OK, malformed 차단 동작. **라이브 무력화 아님.**
- 로컬 재현 실패: py3.14, py3.12+핀 재구성(`fhir_core 1.1.10`) 양쪽 다 정상 raise. CI 러너는 이 VM에 없어 직접 조사 불가.
- **추측으로 고치는 대신 관측을 넣었다**: `writeback.validator_available()` 신설 → (a) `/health/deps.meta.fhirValidator`로 **운영에서 무력화 감지 가능**(`all_ok` 판정에는 미포함 — 성격이 다르고 미탑재가 서비스 다운은 아님), (b) `test_fhir_validator_is_actually_installed`가 **설치 결함과 검증 로직 결함을 먼저 가른다**. 다음 CI 실행이 "검증기 미탑재"인지 아닌지를 명시적으로 보고한다.

> **설계 노트**: `_validate_fhir`의 ImportError soft-skip은 의도된 선택이다(배포 이슈가 임상 write를 통째로 막지 않도록·SOUP-20). 그 대가가 "게이트가 조용히 꺼짐"이므로, 동작은 그대로 두고 **관측 가능성만** 추가했다. 임상 쓰기 동작 변경 없음.

844 passed(+1)·ruff clean.

---

## [v1.20.70] 2026-07-30 — 🔑 SMART id_token 검증을 RS256(JWKS)으로 — 로그인 전면 중단 복구

> **외부 제보로 발견**(Cerno 파일럿팀 → `cerno/09_twin_알림.md`). Cerno는 트윈 인증 계층을 이식해 쓰는 사이드 프로젝트로, HIS SMART 연동을 붙이다 같은 벽에 부딪혀 알려 왔다.

**증상**: SMART launch가 전부 `/login?error=smart_idtoken`으로 실패. 사용자에게는 이유가 보이지 않는 **조용한 전면 장애**.

**연쇄**:
1. HIS가 `client_secret` 평문 저장을 제거하고 SHA-256 해시로 전환(HIS `4386c4e2`). 그런데 **같은 필드가 id_token HS256 서명 키**였다 → 서버는 해시로 서명, 클라이언트는 평문 보유 → **원리적으로 영구 불일치**.
2. HIS가 이를 비대칭으로 해소 — id_token을 **RS256 + JWKS**로 전환(HIS `64f7d1ff`, 라이브 확인: `smart-configuration.id_token_signing_alg_values_supported=["RS256"]`·`jwks_uri` 게시).
3. 트윈 `verifiedFhirUserUid()`는 `alg !== "HS256"`이면 즉시 `""` 반환 → 서명 검증에 도달조차 못 하고 콜백이 fail-closed(`callback/route.ts`).

**수정**(`lib/smart.ts`·`app/smart/{launch,callback}/route.ts`):
- `verifiedFhirUserUid(idToken, **jwksUrl**, iss)` — HIS JWKS 공개키로 **RS256 검증**(`RSASSA-PKCS1-v1_5`/SHA-256). `kid`로 키 선택, 미상이면 **1회 강제 재페치**(회전 윈도우 대응), `kid` 없는 토큰은 JWKS 키가 유일할 때만 수용(모호성 거부).
- JWKS 페치는 **신뢰 호스트(`isTrustedUrl`)에서만** — 위조 키 주입·SSRF 차단. 5분 캐시.
- `discover()`가 `jwks_uri`를 함께 반환 → 런치 시 **서명된 state 쿠키에 보존**(런치 시점에 신뢰성 검사), 구 쿠키·미보존이면 콜백이 `iss`로 재조회.
- **HS256 폴백은 두지 않는다**. 대칭 수용을 남기면 alg 혼동(대칭키로 위조한 HS256 토큰 수용) 표면만 생긴다. iss·aud(client_id)·exp·`Practitioner/{id}` 엄격 파싱은 종전 유지.

**검증**: `lib/__tests__/smart.test.ts` 신설 — 계약 14건(정상 통과·kid 선택·회전 재페치 / HS256·`alg=none`·타 키 서명·서명 변조·iss·aud·만료·fhirUser 폴백·비신뢰 jwks_uri·빈 JWKS·kid 모호 거부). **웹 vitest 72 passed**(+14)·`next build` OK. HIS JWKS 로 importKey 스모크 확인.

---

## [v1.20.69] 2026-07-21 — 🧹 전체 검토 후속: 경미 항목 정리(NEWS2 docstring·Pulse 서킷)

> 4-에이전트 전체 검토(v1.20.68 문서 갱신)에서 나온 경미 코드 항목 처리. 검토 결과 대부분은 **의도적·표준·이미 투명**으로 확인되어 변경하지 않았고(근거 없는 변경 회피), 실제 정리 대상 2건만 반영.

- **NEWS2 docstring 정합**(`risk/news2.py`): band 설명이 코드와 불일치(문서=`low-medium` 4단계 / 코드=단일 3점을 medium으로 상향한 3값). docstring을 코드에 맞춰 정정하고 "RCP의 low-medium을 보수적으로 medium=urgent로 상향(안전측)"임을 명시. **동작 무변경**.
- **Pulse 서킷 사전등록**(`circuit.py`): `clients/pulse.py`가 `breaker("pulse")`를 쓰나 `KNOWN_CIRCUITS`에 미등록 → `/metrics` 베이스라인 부재였음. `("his","ai")`→`("his","ai","pulse")`. 회귀 테스트 추가.
- **변경 안 함(검토로 정당 확인)**: `_get_token`(데드코드 아님·테스트 보유 SMART 헬퍼)·KDIGO AKI(표준 nadir·출력에 baselineCr/ratio/disclaimer 이미 노출)·PCE 흑인 별도식(의도적 caveat 문서화·preferred=K-CVD/PREVENT)·`patient_require_consent=False`(의도적 보류·HIS가 write 동의 담당).

843 passed(+1)·ruff clean.

---

## [v1.20.68] 2026-07-21 — 🔒 보안 결함 3건 + MCP 응답 비식별 정책(관리 기능)

> 보안 상세 검토 후속. 결함 3건(코드 수정) + MCP PHI 노출 정책결정을 관리 설정으로 도출.

**결함 수정(3)**:
- **`writeback.py` `_handle_403`**: 모든 403을 `ConsentRequired`(200 written:false)로 처리해 **인가 실패를 비동의로 오분류·은폐**하던 결함 수정. 본문에 consent/동의 신호가 있을 때만 비동의, 그 외는 `WritebackError`(감사 WARN).
- **`imaging_stage.py` `_secret`**: 시크릿 미설정 시 하드코딩 상수(`"twin-mesh-stage"`) 폴백 제거 → 공개 리포 상수로 스테이징 토큰 위조 가능하던 경로 차단(fail-closed).
- **`alerts.py` ack/resolve**: 익명 무인가 알림 상태변경 차단(`_require_identity`·환자안전 직결) + 행위자 감사(`ALERT_ACK/RESOLVE by=`).

**MCP 비식별 정책(관리 기능)**:
- **`config.mcp_deidentify`(기본 True·안전)**: MCP 응답의 **직접 식별자 필드**(FHIR `name`·`identifier`·`address`·`telecom`·`birthDate`·개요 `mrn`)를 `_tag`에서 재귀 마스킹 → 외부 LLM 에이전트에 PHI 원문 미전송. 키는 보존·값만 `[비식별]`.
- **정책 예외는 관리자 결정**: `MCP_DEIDENTIFY=false`로 끄면 원문 반환하되 ①startup 경고 로그 고정 ②응답 `meta.deidentified=false` 명시 → 감사에서 'PHI 원문 전송' 응답 수준 식별 가능. 조직·법무가 '소비 에이전트=원내 인증·비식별 불요' 판단 시에만 이탈.
- ※ 완전한 비식별(HIPAA Safe Harbor 18종)이 아니라 명백한 직접 식별자 필드 제거 — 자유서술(SBAR)은 애초 환자명 미포함 설계.

824 passed(+7)·ruff clean.

---

## [v1.20.67] 2026-07-21 — 🔒 보안: 신원 헤더 서명(A1/A2 근본) — 위조 admin 차단

> 보안 검토 High. `X-Twin-User`/`X-Twin-Role`이 검증 없는 헤더라 twin-api 직접 접근 주체가 `admin` 자칭·의료진 사칭 가능(감사 액터·admin 게이트·RAG 소유자 격리 훼손). 프록시는 세션 검증 후 주입하나 백엔드가 출처를 구별 못했다.

**해결**: 프록시가 `hmac(twin_api_key, "{uid}.{role}.{exp}")`를 `X-Twin-Sig`로 서명, 백엔드가 검증. 무효/부재 서명이면 **신원 헤더를 ASGI scope에서 스트립**(익명 강등) → 위조 admin 차단. 다운스트림 56개 소비 지점 **무변경**.

- **`twin/identity.py`(신규)**: `identity_valid()`(서명·만료·role tampering 검증·신원 부재는 통과·키 부재 fail-closed)·`strip_identity_headers()`. 순수 함수·단위 8.
- **`main.py` `_audit_actor` 미들웨어**: enforce ON 시 검증 실패→스트립+Headers 캐시 재생성. **MCP(`/mcp`)는 자체 신뢰경계라 예외**.
- **`route.ts` 프록시**: 세션 검증된 uid/role에 `X-Twin-Sig`/`X-Twin-Exp`(60초) 부착. 시크릿=`TWIN_API_KEY`(프록시·백엔드 공유·추가 배선 0).
- **`config.py`**: `twin_identity_enforce`(기본 False) — 점진 배포.

> **2단계 배포 완료(2026-07-21)**: v1.20.67 off 배포 → 프록시 서명 라이브 확인 → `.env TWIN_IDENTITY_ENFORCE=true` 활성. **프로덕션 검증**: 프록시 경유 admin=200(웹 정상)·**직접 위조 admin(서명無)=403(스트립)**·직접 유효서명 admin=200. A1/A2 위조 차단 라이브 확증.

817 passed(+10)·웹 빌드 OK.

---

## [v1.20.66] 2026-07-21 — 🔒 보안: Redis 인증(requirepass) — SMART 토큰 평문 보호

> Redis에 SMART per-user 토큰(살아있는 HIS access_token)이 저장되는데 `requirepass`가 없어 컨테이너 네트워크 내 임의 서비스가 토큰 탈취·`patient` 필드 조작(IDOR 우회) 가능했다.

- **`docker-compose.yml`**: `twin-redis`에 `--requirepass` 적용. **`${TWIN_REDIS_PASSWORD:?}`로 미설정 시 기동 실패**(무인증 Redis 방지). healthcheck는 `REDISCLI_AUTH`로 인증(프로세스 목록 노출 회피).
- **연결 무변경**: api·worker·web 모두 `TWIN_REDIS_URL` 단일 환경변수 연결 → URL에 비밀번호를 넣으면 코드 수정 0.
- 프로덕션: 서버 `.env` 강력 비밀번호 설정 후 재배포. **라이브 검증**: 무인증 접근 `NOAUTH`·틀린 비밀번호 `WRONGPASS`·서비스 `redis:True`. 활성 SMART 토큰 0건이라 무손실.

애플리케이션 코드 무변경(인프라 설정).

---

## [v1.20.65] 2026-07-21 — 🔒 보안 하드닝: 미인증 원격 PHI 접근 차단(A3 Critical) + 2건

> 4영역 병렬 보안 검토(인증·PHI·쓰기·인젝션)에서 발견한 **라이브 확증 Critical 1건** + High/Medium 2건.

### 🔴 A3 [Critical] 미인증 원격 PHI 접근 — 경로 traversal로 세션 게이트 우회

**확증**: `GET /api/twin/api/v1/imaging/staged/..%2F..%2Fpatients%2F{id}%2Foverview` → 정상 401인데 **twin-api 도달**(404/502). `middleware.ts` staged 세션 예외가 `%2F` 미디코딩으로 매칭되고, 프록시 `route.ts`의 `path.join`+`fetch` URL 정규화가 traversal을 완성해 **HIS 토큰·세션·API 키 없이** PHI GET 라우트 도달.

**수정(심층방어 2중)**: `lib/pathGuard.ts`(신규·`hasTraversal` 인코딩/다중인코딩 탐지·`STAGED_RE` 단일 세그먼트 제한·`badSegments`)·middleware 진입 400·프록시 세그먼트 검사. 회귀 `pathGuard.test.ts`(8·라이브 벡터 고정). **배포 후 라이브 재검증**: 우회 페이로드 → 400 BAD_PATH, 정상 토큰·인증 경로 무회귀.

### 🟠 A-1 [High] imaging `clinical_info` 무가드 → PHI가 AI 서버로 전송

`/analyze`·`/dual-read`가 `clinical_info` 자유텍스트를 검증 없이 AI 전송(`translate`만 가드). → `_guard_clinical_info()` 신설·AI 호출 전 차단. 회귀 +2.

### 🟡 C-1 [Medium] worker 로그 스크럽 미부착(INV-TEL-01 사각)

`twin-worker`가 `main.py` lifespan 미임포트라 `install_log_scrubbers()` 미호출 → 인제스트 예외의 `Patient/{id}` 평문 잔존. `worker.py`에 직접 부착.

### 후속 백로그(검토 식별·게이트/설계)

신원 헤더 위조(→v1.20.67 해소)·Redis requirepass(→v1.20.66)·렌더 JPEG 번인 PHI·`_PHI_ID_RE` 이름 미탐지·동의 게이트 403 오분류·`imaging_stage` 서명키 폴백·프롬프트 인젝션(상류 오염 전제).

807 passed(+2 백엔드·+8 웹)·웹 빌드 OK.

---

## [v1.20.64] 2026-07-21 — 14b 비결정 **원인 규명**: 표본이 아니라 캐시 콜드/웜 (v1.20.63 자성 정정)

> AI 서버 조사(S6 회신)로 원인이 밝혀졌고, **v1.20.63에서 기록한 "N=5 표본 부족" 자성이 부정확**했음이 데이터로 확인됐다. 정정한다.

### 실제 원인 — KV/프리픽스 캐시 상태

AI 서버 조사: 배칭 가설(`NUM_PARALLEL`)은 **A/B로 기각**됐고, 집계 대신 **순서**를 보니 순차 8회 중 **첫 호출만 다르고 이후 7회 전부 동일**했다. 원인은 **캐시 콜드/웜 상태**이며, `NUM_PARALLEL=1`이 안 들었던 것도 매번 재시작 직후라 항상 콜드에서 시작했기 때문. 갈리려면 **①캐시 상태 흔들림 ②증폭할 생성 길이**(120토큰은 콜드에서도 안 갈림·트윈은 2048) 두 조건이 동시에 필요하다.

이 틀로 트윈 관측이 전부 설명된다 — 케이스별 편차, 운영에서 8종까지 벌어진 것(내부 트래픽이 요청 사이 캐시 교란), 7b가 결정적이던 이유(`MAX_LOADED=1` 축출→단독 서빙 격리 + 짧은 출력).

### 트윈 실측 재확인 (v1.20.64)

| 조건 | 14b | 7b |
|---|:--:|:--:|
| 웜 상태 순차 8회 | **고유 1**(전건 동일) | — |
| **여러 환자 교차 3사이클**(A→B→C ×3·실사용 패턴) | **전건 결정적** | **전건 결정적** |

### 자성 정정

- ❌ v1.20.63 기록: *"N=5는 비결정성 검출에 불충분"* → **부정확**. N=5여도 웜이었으면 전부 일치했을 것이고, 표본 수가 아니라 **콜드 혼입**이 문제였다.
- ✅ 정확한 교훈: **재현성 측정은 캐시 상태를 통제해야 한다** — 측정 전 **워밍업 1회를 버린다**. N 상향은 보조 수단일 뿐 해법이 아니다.
- 하니스 2종(`vnv_s10_reproducibility`·`vnv_model_comparison`)에 **워밍업 1회** 추가. `config.py` 주석도 원인 기준으로 교체.

### 14b 채택 가능성

서버 결론대로 **워밍업 프로토콜만 갖추면 채택 가능**하며, 트윈 실측에서도 실사용 교차 패턴에서 결정적이었다. 다만 **재전환은 별도 결정**으로 남긴다(지연 2.3배·콜드 시작 시 첫 호출 차이라는 알려진 한계를 V&V에 조건으로 명시해야 함).

> **교훈(서버·트윈 공통)**: 그럴듯한 가설도 A/B로 검증할 것 — **배칭 가설은 양측이 모두 지목했으나 오답**이었다. 그리고 **집계가 아니라 순서를 보면 구조가 드러난다**.

805 passed·런타임 무변경(하니스·주석).

---

## [v1.20.63] 2026-07-21 — 🔙 **14b 전환 롤백** (⚠️원인 분석은 v1.20.64에서 정정)

> v1.20.62 전환을 **되돌린다**. 전환 판단의 근거였던 동등성 비교가 **N=5로 부족**해 14b의 비결정성을 검출하지 못했다. 배포 후 S10-1(N=10) 재검증에서 드러나 즉시 롤백.

### 무엇이 틀렸나

| 검증 | N | 당뇨·CKD 재현성 |
|---|:--:|---|
| `vnv_model_comparison.py`(전환 근거) | **5** | 동일 → "재현성 OK" 오판 |
| **`vnv_s10_reproducibility.py`(배포 후)** | **10** | **고유 출력 8개** ❌ |

qwen2.5:14b는 **seed 고정에도 비결정적**이다(당뇨·CKD 10회 중 8가지·심부전 2가지). 7b는 동일 조건 N=10 전건 동일. **비결정성은 표본이 작으면 우연히 감춰진다** — N=5에서는 5회가 우연히 일치했다.

### 조치

- `ai_chat_model` → **`qwen2.5:7b`** · digest → `845dbda0ea48` 복귀. 파라미터 불변.
- **`vnv_model_comparison.py` N 5 → 10** + 파일 상단에 오판 사례 경고 명시(재발 방지).
- `config.py`에 **14b 채택 불가 사유**를 실측과 함께 주석 고정.

### 규제적 의미 — PCCP L1의 진짜 교훈

[표8-1] 경미 판정 조건인 *"핵심 임상 성능이 허가 범위 내임을 확인"*에서 **"확인"의 표본이 불충분하면 확인이 아니다.** 이번 사례는 그 실패를 실증했고, 결과적으로 **[표7-7] 출력 비결정성 위해가 프로덕션에 잠시 재도입**됐다(약 40분). 향후 모델 교체는 **S10-1과 동일한 N≥10**을 필요조건으로 한다.

> **정직 기록**: 전환을 권고·배포한 판단은 틀렸다. 다행히 S10-1 하니스가 배포 후 검증에서 잡아냈다 — **하니스가 없었다면 비결정 출력이 임상 화면에 그대로 남았을 것.**

### 14b 후속(AI 서버 문의 대상)

seed 고정에도 비결정적인 원인(배치 처리·GPU 병렬 리덕션 순서·다중 인스턴스 서빙 등) 규명 필요. 원인 해소 시 N≥10 재검증 후 전환 재검토(품질 67.5% vs 60.5%·출력 풍부도 10→15는 여전히 매력적).

805 passed·ruff clean·런타임 변경(모델 복귀)→배포.

---

## [v1.20.62] 2026-07-21 — LLM 모델 7b→14b 전환 (**PCCP L1 첫 적용 사례** · ⚠️v1.20.63에서 롤백)

> AI 서버 권고(품질 67.5% vs 60.5%) 재검토. [표8-1] 경미 판정 조건 *"핵심 임상 성능이 허가 범위 내임을 확인한 경우"*를 **하니스로 실측 확인**한 뒤 전환 — PCCP L1 절차의 첫 실제 적용.

### 성능 동등성 실측 (`scripts/vnv_model_comparison.py` 신규)

동일 조건(프롬프트·temp 0.2·seed 42·max_tokens 2048)에서 3 케이스 × 5회 × 2모델:

| 기준 | qwen2.5:7b(현행) | **qwen2.5:14b(후보)** |
|---|:--:|:--:|
| ① 재현성(seed 고정 N회 동일) | ✅ | ✅ |
| ② 구조 무결(유효 JSON·status·guidance≥1) | ✅ | ✅ |
| ③ 언어 안정(중국어 0) | ✅ | ✅ |
| ④ 수치 충실(입력값 왜곡) | 0건 | **0건** |
| ⑤ 지연(평균/최대) | 6.0s / 6.6s | **13.5s / 17.1s** (2.3×) |
| 출력 풍부도(cautions+guidance 합) | 10 | **15** |

→ **기술 기준 전건 충족**. 특히 "정상 대조" 케이스 출력 항목이 1 → 4로 개선(정상 환자에게도 유의미한 관리 지도).

### 전환 판단

- **지연 2.3배는 수용**: `CdsTab`이 `useEffect` 비동기 로드 + `nState` 로딩 상태를 이미 갖춰 **narrative는 CDS 탭 한 카드만 채우고 차트 전체를 블로킹하지 않는다**(위험점수·활력·검사는 즉시 표시).
- `ai_chat_model` → `qwen2.5:14b` · `ai_chat_model_digest` → `7cdf5a0187d5`(라우팅 `models` 맵 확인값). 드리프트 폴링이 새 digest 기준으로 대조.
- **파라미터는 불변**(temp 0.2·seed 42) — 모델 교체와 파라미터 변경을 섞지 않는 원칙 유지.

### [표8-1] 판단 기록

핵심 임상 성능(재현성·구조 무결·언어 안정·수치 충실)이 **동등 이상**임을 실측 확인 → **경미한 변경**으로 기록·보고 처리. 성능 저하가 확인됐다면 중요한 변경(변경허가)으로 처리했을 것.

**부수**: 테스트 픽스처의 pipeline 모델이 `qwen2.5:14b` 하드코딩이라 전환 후 "모델 부재" 케이스가 우연 일치 → `pipeline-only:3b`로 분리.

805 passed·ruff clean·런타임 변경(모델 교체)→배포.

---

## [v1.20.61] 2026-07-21 — S10-3 게이트 복원·전건 PASS (FMEA F20 RPN 24→16)

> v1.20.60 confidence 전환의 효과를 하니스로 확정. v1.20.56에서 "트윈 보장 불가"로 **게이트에서 뺐던 무관 차단을 게이트로 복원**.

- **하니스 게이트 ③ 복원**(`scripts/vnv_s10_groundedness.py`): "무관 입력 → 근거 0개"를 다시 게이트로. **프로덕션 전건 PASS** — 무의미·비임상 6종(무작위 토큰 2·영어 기술어 2·일반 한국어 2) **전부 0개**, 관련 임상 5종은 3개씩 유지.
  - 오인용 추이: **3.0**(필터 전) → **0.8**(relevance 필터·v1.20.55) → **0.0**(confidence 필터·v1.20.60)
  - 게이트 복원 근거: 이전엔 `relevance`가 RRF 순위 점수라 **원리적으로 분리 불가**였으나, `confidence`(코사인)로 실측 완전 분리(임상 0.503~0.715 vs 무의미 0.402~0.474) → **이제 트윈이 보장 가능**.
- **V&V S10-3**: 🟡부분 → ✅ **PASS**. ①출처 발행기관 확보(S1)·②출처없는 근거표시 0(v1.20.46)·③무관 완전 차단(v1.20.60). 잔여=URL·DOI(AI 서버 코퍼스 미보유·협의 중).
- **FMEA F20**(정보 생성 오류): **D 3→2, RPN 24→16**. groundedness 하니스로 검출 수단 확보 + confidence 필터로 오인용 차단. §3.2·§5.1 반영.

> **정직 노트**: v1.20.56에서 게이트를 낮춘 것은 "통과시키려"가 아니라 *당시 트윈이 보장할 수 없었기 때문*이었고, 서버가 근본 원인(RRF)을 고치자 **원래 자리로 복원**했다. 게이트는 "이상"이 아니라 "실제 보장 가능한 것"에 긋되, **보장 범위가 넓어지면 다시 올린다**.

805 passed·ruff clean·런타임 무변경(하니스·문서).

---

## [v1.20.60] 2026-07-21 — 근거 필터를 confidence(코사인)로 전환 — S10-3 완전 분리 달성

> AI 서버가 4차 요청 **S2·S1을 서버측 결함으로 확인·수정**(v2.124.17). 트윈이 이를 소비해 **오인용 "완화"→"완전 차단"** 으로 격상.

### S2 근본 원인 — relevance는 유사도가 아니었다

AI 서버 회신: `relevance`는 **하이브리드 검색 RRF(순위 융합) 점수 ×100**이었다. RRF는 **순위만 인코딩**하므로 1순위 문서는 내용과 무관하게 항상 ~1.6을 받는다 → **그 숫자엔 유사도 정보가 원리적으로 없어** 트윈이 임계를 아무리 올려도 걸러질 수 없는 구조였다(v1.20.56에서 "트윈 보장 불가"로 판정했던 것의 실제 원인).

→ 서버가 **`confidence`(0~1 코사인) 신설**. 프로덕션 실측(2026-07-21):

| 구분 | confidence |
|---|---|
| 임상 키워드(당뇨·CKD·ASCVD·고혈압·심부전) | **0.503 ~ 0.715** |
| 무의미·어휘 노이즈(무작위 토큰·quantum·날씨·음악) | **0.402 ~ 0.474** |

**갭이 깨끗**(0.474~0.503) → 트윈 임계 **0.49** 채택(중앙값). 서버 LLM 컨텍스트 게이트는 0.45이나, **화면에 "근거"로 표시**하는 트윈은 더 엄격해야 한다(무관 근거 표시=오인용 / 빈 배열=안전한 실패).

- **`evidence.cite()`**: `confidence` 우선 필터(임계 0.49), 미제공 시 `relevance` 폴백(구버전 무회귀). **RRF 함정 회귀 테스트**(confidence 0.42인데 relevance 1.7인 항목 → 제외).
- **`config.py`**: `evidence_min_confidence=0.49` 신설(실측 근거 주석). `evidence_min_relevance`는 폴백으로 유지.

### S1 — 출처에 발행기관 노출

서버가 빈 문자열 하드코딩을 수정 → `source`에 **발행기관** 채워짐(실측: "대한당뇨병학회"·"AUA BPH 가이드라인"). `version` 필드도 신설(현재 빈값). URL·DOI는 코퍼스 미보유로 보강 범위 협의 중.

### models 맵 직접 대조

라우팅 API에 **`models` 맵(모델명→digest·38종)** 신설 → `_digest_for_model()`이 **1순위로 직접 조회**(간접 추론 제거), `routes` 순회는 폴백.

테스트 +3(confidence 필터·RRF 함정·폴백 유지). **805 passed**·ruff clean·런타임 변경→배포.

---

## [v1.20.59] 2026-07-21 — LLM 모델 교체 감지 폴링 (request3 ③ 완결)

> 가이드라인 p.27: *"외부 상용 LLM은 갱신 시점과 방식이 투명하게 공개되지 않은 채 수시로 갱신 (…) 제조사가 실질적 변경이 발생하였는지를 인지하기 어렵게 만든다"* → **인지 자체가 규제 요건**. v1.20.57~58의 판정 코어를 주기 폴링·알림으로 결선.

- **`worker.py::_scheduled_llm_model_drift`(신규)**: `settings.llm_model_check_hours`(기본 6h) 주기로 `check_chat_model_drift()` 실행 → 결과를 `llm-model-status` Twin 행에 영속. **위험분포 드리프트와 동일 패턴**(상태 영속 → `compute_alerts` 통합 발행 → `reconcile`/`dispatch`).
- **`alerts.py`**: `status == "drift"` + **48h 신선도 가드** 통과 시 `llm_model_drift` 알림(medium) 발행 — 메시지에 `모델·expected→live digest·엔진` 명시로 [표8-1] 변경 등급 판단에 바로 쓰이게. `match`·`unknown`은 무알림(오탐 방지).
- **라이프사이클**: 모델 복귀 시 `reconcile_alerts`가 자동 resolved(기존 드리프트 규약 재사용).
- **`config.py`**: `llm_model_check_hours=6`(모델 교체는 빈번치 않음).
- 테스트 +4(drift 발행·match/unknown 무알림·stale 억제·reconcile 라이프사이클).

**request3 ③ 완결**. 잔여: ①질의서(조직)·④정답셋(대형·서버 자문)·⑤med42 경고(원문 동기화 후)·⑦아바타(데이터).

803 passed(+4)·ruff clean·런타임 변경(워커 잡)→배포.

---

## [v1.20.58] 2026-07-20 — 라우팅 digest 파싱 실측 정정 (추측 구현 → 실 계약)

> v1.20.57의 라우팅 파싱이 **추측 구조**여서 프로덕션에서 `unknown`을 반환 → 실 계약 확인 후 정정. "사전배선은 E2E 실측 전까지 미검증" 원칙의 재확인.

- **실 계약 실측**(AI 서버 v2.124.14 `GET /api/models/routing`): `{"server_version", "engine":{name,version}, "pin_public_models", "note", "routes":{"<path>": {model,digest} | {pipeline:[...]}}}`.
  - **`/v1/chat/completions`는 `model=None`**(호출자 명시 경로) → **그 경로엔 digest가 없다**. 트윈이 model을 명시 고정하므로 서버 note("허가 트래픽은 model 명시 고정 권장")와 정합.
  - **`qwen2.5:7b` digest = `845dbda0ea48`** — v1.20.57 config 고정값과 **일치 확인**(reference·explain·translate 경로).
  - `/api/medical/dur/*`도 `model=None` → R2 회신(LLM 미사용·결정적 DB 조회)과 일치.
- **정정**: `_digest_for_model()` 신설 — `routes` 하위 + **pipeline 단계**까지 탐색해 *트윈이 명시한 모델을 쓰는 경로*의 digest를 찾는다. `check_chat_model_drift()`가 서버 note의 **"판본 3요소"(digest+태그+엔진 버전)** 중 엔진 버전·server_version도 함께 보고.
- 테스트 실 계약 구조로 갱신(+2: pipeline 탐색·모델 부재 시 unknown).

799 passed(+2)·ruff clean·런타임 변경(파싱)→배포.

---

## [v1.20.57] 2026-07-20 — AI 서버 request3 대응: digest 고정·모델 드리프트 감지·가드 활성화 반영

> AI 서버 3차 요청(request3) 중 **무게이트 3건** 처리(②digest·§0-①가드·⑥컨텍스트). 나머지(①질의서·④정답셋·⑦아바타)는 조직/대형 게이트.

### ② R3 digest 고정 + 모델 드리프트 감지 (신청서 §12)

- **`config.py`**: `ai_chat_model_digest="845dbda0ea48"`(R2 회신 qwen2.5:7b digest) 신설.
- **`clients/ai.py`**: `inference_manifest()`에 `model_digest` 추가(§12 상용 LLM 버전 기재). `model_routing()`(`GET /api/models/routing` 조회·서버 미지원 시 None)·`check_chat_model_drift()`(고정 digest ↔ 라이브 대조·불일치 시 **[표8-1] 변경 판단 경고**·미확정 시 unknown graceful) 신설.
- 테스트 +3(manifest digest·drift match/drift·API 부재 unknown).

### ① §0-① 가드 활성화 반영 (구조적 보장으로 격상)

- AI 서버가 자체 파인튜닝(`werub-medical:7b`)을 트윈 경로에서 **가드로 구조적 차단**(회신 §0). 이전 "라우팅 설정상 미관여"(활성 설정 의존) → **구조적 보장**.
- **FMEA F24**: LLM 서술 편향 통제에 "가드로 파인튜닝 구조적 차단·**라우팅 드리프트 유입 잔여위험 해소**" 추가. **PCCP §1.3**: 가드 반영(트윈 소비 모델은 전부 외부 공개 FM).

### ⑥ 컨텍스트 초과 처리 확인 (R4)

- chat 소비처가 R4 회신(ctx 초과 시 에러 반환)을 **명시 에러로 안전 처리** 확인: narrative=결정론적 요약 폴백·narrative-ask=502(`patients.py` try/except). 조용한 절단 경로 부재. FMEA F21에 기재.

### 잔여(게이트) — request3 미처리분

- **① 식약처 질의서 제출·판정 공유**(조직·규제) · **③ 라우팅 폴링 통합**(코어는 `check_chat_model_drift` 완료·주기 워커 배선은 후속) · **④ [표6-2] V&V 정답셋 설계**(대형·AI 서버 자문) · **⑤ med42 개발사 경고 기재**(request3 원문 동기화 후) · **⑦ 아바타 #2 CT·#4 ECG**(데이터 게이트).

797 passed(+2)·ruff clean·**런타임 변경(digest·라우팅 헬퍼)→배포**.

---

## [v1.20.56] 2026-07-20 — S10-3 하니스 정직화 (게이트를 트윈 보장분으로 정정)

> v1.20.55 S10-3 검증 표현 정정. "무관 근거 0 차단"은 **실측상 불가**임을 확인하고, 게이트를 트윈이 실제 보장하는 것으로 재정의.

- **실측 재확인**: 벡터검색은 **무작위 토큰(`qwzxpk lmnrst`·`zzz9xk4q7`)에도 근거 1개를 근사 매칭**한다. relevance 임계(1.3)로 "무관 근거 0"은 **트윈 보장 불가**(임계를 관련 최소 1.4↑ 올리면 진짜 근거 손실). v1.20.55의 "무관 키워드 근거 0 차단 확인"은 부정확 → 정정.
- **하니스 게이트 재정의**(`scripts/vnv_s10_groundedness.py`): 게이트 = **①관련 근거 확보 ②출처 무결**(트윈 보장분)만. "무관 차단"은 게이트에서 제거하고 **relevance 필터 완화 효과를 정량 관찰**(무관 입력 평균 근거 **3.0→0.8개**). **게이트 PASS**.
- **정직 원칙**: 통과시키려 기준을 낮춘 게 아니라, **트윈 통제 가능분과 AI 서버 검색 품질 의존분을 분리**. 완전 차단·리랭킹은 AI 서버 게이트(요청 대상). 실사용 방어(진단 키워드만 호출)는 유효.
- FMEA F20·V&V S10-3 표현을 "완화"로 정정(완전 차단 아님).
- **교훈**: 하니스 3종(S10-1 빈 cautions·S10-2 목표혈압·S10-3 무관 차단) 모두 초판이 "완벽"을 게이트로 기대했다 임상·시스템 현실과 만남. **검증 게이트는 "이상"이 아니라 "실제 보장 가능한 것"에 그어야 한다** — 이 정련이 V&V의 본질.

런타임 무변경(스크립트·문서만). 795 passed 유지.

---

## [v1.20.55] 2026-07-20 — 근거 관련성 필터 (evidence 오인용 차단) + V&V S10-3

> S10-3 groundedness 검증 중 **실 결함 발견**: `cite()`가 AI 서버 `relevance` 신호를 버려 무관 근거가 환자 차트에 표시될 수 있었음. [표7-1] 오인용.

### 발견 — 무관 키워드에도 근거 반환

프로덕션 실측(`evidence.cite()`): 무의미 키워드 `xyzzy무의미키워드123`에도 근거 3개(비만·협심증·바이러스감염) 반환. AI 서버 벡터검색이 **관련성 임계 없이** 항상 상위 N개를 반환하는데, `cite()`가 원응답의 `relevance` 필드를 **버리고** 있었음. 실 임상 키워드는 실제 진단명으로 호출되나(오탐 낮음), 관련성 낮은 근거가 섞일 수 있는 구조.

### 실측 기반 임계 도출

| 키워드 유형 | relevance 관측 |
|---|---|
| 관련 임상(당뇨·CKD·ASCVD·고혈압·심부전) | **1.4 ~ 1.7** |
| 무관(무의미·automobile·날씨) | **~1.0** |

→ `evidence_min_relevance = 1.3`(관련 최소 −0.1) 신설. 명확한 분리 구간.

### 수정

- **`evidence.cite()`**: `relevance < 임계` 근거 제외. **`max_items`는 필터 후 적용**(무관 근거가 상위를 점유해 관련 근거를 밀어내지 않도록). `relevance` 필드 부재(구버전/폴백) 시 무필터 통과(무회귀).
- **`config.py`**: `evidence_min_relevance` 신설(운영 조정 가능·실측 근거 주석).
- 모듈 docstring 불변식 ② 추가. 테스트 +4(임계 필터·필드 부재 통과·max_items 순서·경계값).

### V&V S10-3 (`scripts/vnv_s10_groundedness.py` 신규)

실 AI 서버 검증 — 게이트 ①관련 키워드 근거 확보 ②출처 무결(title). **프로덕션 실행: 게이트 PASS**. relevance 필터 완화 효과: 무관 입력 평균 근거 **3.0→0.8개**(완전 차단 아님 — v1.20.56 정정 참조).

- **S10-3 상태**: ② 출처 없는 근거표시 0건 ✅(v1.20.46) · 게이트(관련 확보·출처 무결) ✅ · relevance 필터 오인용 **완화** ✅(3.0→0.8·완전 차단 아님) · **잔여**: 완전 차단(AI 서버 랭킹)·`source` url/doi(AI 서버 미채움) → AI 서버 요청.
- **한계(정직)**: narrative(주장)와 evidence(근거)는 독립 생성이라 "주장↔근거 문장 일치"는 강제 대상 아님(RAG 아님). 본 검증은 근거 자체 관련성·출처 무결에 한정.
- **FMEA F20**(정보 생성 오류): 오인용 통제 추가(관련성 필터) 반영.

795 passed(+3)·ruff clean·**런타임 변경(evidence 필터)→배포**.

---

## [v1.20.54] 2026-07-20 — V&V S10-2 수치 충실도 검증 (LLM 수치 왜곡 0건 실증)

> [표7-2] "수치·단위 왜곡"은 임상 의사결정을 직접 오도하는 고위험 환각. 규칙 기반 하니스(LLM-judge 아님·p.22 준수)로 정량 검증.

- **`scripts/vnv_s10_faithfulness.py`(신규)**: 입력 요약의 검사 수치(eGFR·HbA1c·EF·NEWS2·SBP)가 LLM 출력에서 **왜곡되지 않는지** 검증. **3 임상 시나리오 × 5회**. **프로덕션 실행: 전건 PASS**(현재상태 기술 수치 왜곡 0건).
- **검증 경계 확립(정직 기록)**: 초판이 `guidance`의 **관리 목표값**("혈압을 140/90 이하로 유지")을 입력값(SBP 168) 왜곡으로 **오탐 FAIL** 처리 → **목표값 vs 현재값**은 다르다. 검증 범위를 **`status`+`cautions`(현재 상태 기술)로 한정**하고 `guidance`(관리 목표)는 제외하도록 정련. 이 구분이 본 검증의 핵심 산물(S10-1의 "정상환자 빈 cautions" 정련과 같은 패턴 — 하니스가 임상 맥락을 배워가는 과정).
- **`test_vnv_s10_faithfulness.py`(+6)**: 판정 로직 회귀 — 현재값 왜곡 검출·일치/미언급 통과·소수 관대·**guidance 목표값 배제**(오탐 회귀 방지).
- **FMEA F21**(임상 중요정보 누락·왜곡): 잔여위험 중→낮음~중, 수치 왜곡 검증 완료 반영.
- **V&V S10-2**: 🔴 → 🟡 **부분 PASS**(① 수치 충실 ✅ / ② 진단·약물 환각·③ 누락률은 정답셋 필요·잔여).
- **한계 명시**: 진단명 추가·약물 환각은 자연어 경계 모호(관리조언 "혈당강하제 고려"는 정상·특정약물 단정만 문제)라 규칙 기반 오탐이 커 제외. 수치 왜곡이라는 가장 명확·고위험 부분집합에 집중.

792 passed(+6)·ruff clean·런타임 무변경(스크립트·테스트·문서).

---

## [v1.20.53] 2026-07-20 — V&V S10-1 재현성 정식 검증 (FMEA F26 RPN 6→3·PCCP L5 경미 판정 근거)

> [표6-1] 재현성 합격기준을 실 AI 서버 N=10 하니스로 정식 검증. v1.20.52 예비 실측(3회)을 사전정의 프로토콜로 승격.

- **`scripts/vnv_s10_reproducibility.py`(신규)**: 실 AI 서버 재현성 검증 하니스. 외부 호출 필요라 단위 스위트 밖(scripts/). **4 임상 시나리오(당뇨·CKD/심부전/정상대조/복합고위험) × 10회 = 40호출**. 합격기준 ①재현성(seed 고정 완전 동일) ②구조 무결(원문 유효 JSON·`status`·`guidance`≥1) ③언어 안정(중국어 혼입 0). **프로덕션 실행 결과: 전건 PASS**(고유출력 1개·구조 무결·중국어 0). seed 고정이라 **재실행 시 동일 결과**(V&V 증거 재현성 보장).
- **하니스 정련(정직 기록)**: 초판이 "정상 대조" 환자의 **빈 `cautions`를 오탐 FAIL** 처리 → 정상 범위 환자에겐 주의점이 없는 게 임상적으로 옳음. **파손된 빈 것(v1.20.51 배열 미닫힘)과 정당한 빈 것을 원문 JSON 유효성으로 구분**하도록 기준 정련. 이 구분 자체가 V&V 활동의 핵심 산물.
- **`test_vnv_s10_harness.py`(+9)**: 하니스 판정 로직 회귀 — v1.20.51 결함(배열 미닫힘) 파싱 실패로 포착·정상환자 빈 cautions 허용·중국어 탐지·시나리오 비식별. 하니스가 조용히 거짓 PASS를 내는 것 방지.
- **FMEA F26**: D 2→1, **RPN 6→3**(재현성 정식 검증으로 검출도 확보). §3.2·§5.1 반영.
- **PCCP §1.2**: 성능 기준선 🔴→🟡 **부분 충족**(S10-1 재현성 ✅). → **L5(추론 파라미터 재조정) 변경이 이제 경미 판정 가능**(성능 동등성을 재현성 하니스로 확인). L1/L6 전면 경미엔 S10-2 충실도·S10-3 groundedness 추가 필요.
- **V&V S10-1**: 🟡 → ✅ **PASS**(40호출 증거·재현 가능).

786 passed(+9)·ruff clean.

---

## [v1.20.52] 2026-07-20 — 🔥 긴급: temperature=0 출력 파손 수정 (결정성은 seed로)

> v1.20.51 배포 직후 **E2E 임상 경로 검증에서 출력 파손 발견 → 즉시 수정**. "파라미터를 고정했다"와 "출력이 여전히 유효하다"는 별개이며, 후자를 검증하지 않으면 조용히 임상 정보를 잃는다는 사례.

### 발견 — temperature=0이 임상 내용을 유실시킴

배포 후 실 환자 내러티브 경로를 E2E 검증하니 `cautions`·`guidance`가 **0개**로 나왔다. 원문 확인 결과:

```
{"status":"고혈압과 당뇨병 관리 필요","cautions":["eGFR가 48…주의해야 합니다.",
 "당뇨병 및 고혈압 관리로 인해 심혈관 질환 위험 증가应注意患者的摘要：72岁男性…","guidance":[…]}
```

- **한국어 → 중국어 언어 붕괴**(qwen2.5의 greedy decoding 실패 모드)
- **`cautions` 배열이 닫히지 않음**(`]` 누락) → JSON 구조 파손
- `_parse_narrative`의 균형 중괄호 파싱이 `status`만 건지고 **주의점·관리지도 전량 유실** = [표7-2] 임상 중요정보 누락
- `finish_reason=stop`이라 **잘림 경고로도 안 잡힘**. temperature=0이므로 **항상 같은 깨진 출력**을 재생산

### 수정 — 결정성의 수단은 seed, greedy가 아니다

프로덕션 실측 비교:

| 설정 | 3회 반복 동일 | JSON 유효 | cautions/guidance |
|---|:--:|:--:|---|
| temp=0 | ✅ | ❌ **파손** | **유실** |
| temp=0.3 | ❌ | ✅ | 2 / 3 |
| **temp=0.2 + seed=42** | ✅ | ✅ | **2 / 4** |

→ `ai_chat_temperature` 0.0 → **0.2**, **`ai_chat_seed=42` 신설**(AI 서버 회신 R3: seed 적용됨). **결정성과 출력 유효성을 동시에 확보**.

- `config.py`: seed 추가·temperature 상향. 주석에 "**greedy가 가장 보수적이라는 가정은 이 모델에서 반증됨**·값 변경 시 재실측 필수" 명문화.
- `clients/ai.py`: body에 `seed` 전송·`inference_manifest()`에 seed 포함·docstring에 실패 사례 기록.
- 테스트: `assert settings.ai_chat_temperature > 0.0` 회귀 고정(temp=0 재도입 차단).
- FMEA F26·V&V S10-1·PCCP §1.2 실측 근거를 seed 기준으로 정정.

### 교훈

**[표7-7] 비결정성 통제와 [표7-2] 정보 누락 통제는 상충할 수 있다.** "보수적 파라미터"를 규제 요건대로 적용했더니 다른 위해가 발생했고, **출력 유효성을 함께 검증하지 않았으면 프로덕션에서 임상 정보가 조용히 사라진 채 남았다**. V&V S10-1(재현성) 합격기준에 *"스키마 100% 준수"*를 넣어둔 것이 이 발견을 유도했다.

777 passed·ruff clean.

---

## [v1.20.51] 2026-07-20 — R3 추론 파라미터 고정 (`/v1/chat/completions` 전환·FMEA F26 해소)

> AI 서버 2차 회신(Q1~Q4·R2 모델표) 수령 → **식약처 LLM 가이드라인 §11 "제조사가 고정한 호출값" 요건 충족**. [표7-7] 출력 비결정성 위험통제.

### 문제 — 출력이 실제로 비결정적이었음 (프로덕션 실측)

구 `/api/chat`은 **서버 기본값을 쓰고 트윈이 파라미터를 지정할 수 없었다**(AI 서버 회신 R3). 프로덕션에서 정량 확인:

| 조건 | 동일 입력 3회 반복 결과 |
|---|---|
| `temperature=1`(서버 기본값 상태) | **출력 3회 모두 상이**(고유 3) |
| `temperature=0`(고정 후) | **출력 3회 모두 동일**(고유 1) |

→ [FMEA F26](../05-regulatory/fmea-worksheet.md) RPN 24의 실체가 실측으로 확인됐고, 고정으로 해소됨.

### 변경

- **`clients/ai.py::chat()`**: `/api/chat` → **`/v1/chat/completions`**(OpenAI 호환) 전환. `settings.ai_chat_*`(temperature=0.0·top_p=1.0·max_tokens=2048·model) **명시 전송**. 응답은 OpenAI 형식(`choices[0].message.content`) 우선 파싱 + **구형 Ollama 형식 폴백 유지**(서버 롤백 대비·무회귀).
  - **`finish_reason == "length"` 경고 로깅**(신규): max_tokens 잘림은 임상 중요정보가 조용히 누락되는 [표7-2] 경로 → 감시.
  - **`AIClient.inference_manifest()`**(신규): 신청서 §11(제어 로직·파라미터)·§12(상용 LLM 버전) 기재용 런타임 사실 보고. `prompts.manifest()`(프롬프트 버전)와 짝.
  - v1.20.49의 `_request` 단일 진입점 덕에 **호출부 3곳(narrative·narrative-ask·persona) 무변경**(선행 리팩터가 의도대로 작동).
- **`config.py`**: `ai_chat_model`·`ai_chat_temperature`·`ai_chat_top_p`·`ai_chat_max_tokens` 신설 — 값 변경이 [PCCP §1.1 L5](../05-regulatory/pccp-draft.md) 판단 대상임을 주석 명시.
- **모델은 현행 `qwen2.5:7b` 유지**(명시 고정). AI 서버 제시 `qwen2.5:14b` 전환은 **핵심 성능이 바뀌는 변경**([표8-1]·PCCP L1)이라 성능 기준선(V&V S10) 확보 후 별도 판단 — **파라미터 고정과 모델 교체를 한 릴리즈에 섞지 않음**.

### 규제 산출물 반영

- **FMEA F26**: O 4→1, **RPN 24 → 6**(실측 근거). §3.2·§5.1 조치 계획 갱신.
- **PCCP §1.2 선결 조건**: 4건 중 **3건 충족**(파라미터 고정·모델 버전 기록·프롬프트 버전). 잔여 1건=성능 기준선(S10)이며 **파라미터 고정 완료로 이제 즉시 착수 가능**.
- **V&V S10-1 재현성**: 🔴미착수 → 🟡**선결 해소·본검증 대기**(예비 실측 기록·N≥10 정식 하니스로 승격 필요).

### 회신 핵심 (요약)

- **Q1 동일 제조사 확정** → 유형① 요건 검토 필요. 단 **Q2에서 자체 파인튜닝(`werub-medical:7b`)이 트윈 임상 경로 미관여** 확인 → 트윈 소비 모델은 전부 외부 공개 FM. 최종 판정은 식약처 문의.
- **Q2 라우팅**: predict/*=llama3-med42-8b · ADR=meditron · **DUR=LLM 미사용(식약처 정본 DB 결정적 조회)** · reference/explain/translate=qwen2.5:7b. `GET /api/models/routing` 신설로 digest 변화 감지 가능.
- **Q3 = LLM as a judge** → 가이드라인 p.22에 따라 **V&V 합격 근거 아닌 시판 후 모니터링**으로만 인용(트윈 처리 확정).

테스트 +4(파라미터 명시 전송 회귀·OpenAI 파싱·레거시 폴백·잘림 경고·매니페스트). **777 passed**·ruff clean.

---

## [v1.20.50] 2026-07-20 — 규제 문서 stale 자동 검증 (CI 게이트 신설)

> 이번 세션에서만 규제·최상위 문서 stale이 6건 나온 근본 원인 해소: **코드는 pytest·ruff가 검증하지만 문서 서술은 CI가 안 봄**. 코드=SSOT로 두고 문서의 '현재 상태' 주장을 자동 대조.

- **`scripts/check_regulatory_docs.py`(신규)**: 표준 라이브러리만 사용(의존성 0). 코드에서 사실을 읽어 문서의 금지 표현·수치와 대조하는 4개 규칙 — ①**K-CVD 활성**(`_COEF_VERIFIED=True`인데 문서가 "비활성·미가용·계수 게이트" 표기 시 fail) ②**FMEA 고장모드 수**(README·OVERVIEW의 "NN 고장모드" ↔ 실제 F행 개수) ③**AI 서킷**(`KNOWN_CIRCUITS`에 `ai` 있는데 "미배선·부재" 표기 시 fail) ④**버전 헤더**(README 헤더 < 코드 `__version__` 시 fail).
  - **검증 범위 한정**: '현재 상태'를 주장하는 문서만(README·OVERVIEW·HANDOFF·활성 규제 산출물). **changelog·`*.report.md`는 시점 스냅샷**(그 시점엔 정확)이라 제외 — 과거 릴리즈의 "15 고장모드"는 stale이 아님.
  - **`--selftest`**: 각 규칙이 합성 stale을 실제로 잡는지 자기검증(5건). "통과함"이 규칙 작동을 보장하지 않으므로(금지어 오타·정규식 파손 시 조용히 무력화) CI가 실검사와 함께 자기검증도 매번 실행. E2E 실증: README에 "15 고장모드" 주입 → 탐지·복원 후 통과 확인.
- **`.github/workflows/ci.yml`**: `test` 잡에 stale 검증 스텝 추가(ruff 다음·Python 3.12 재사용·의존성 무필요). `--selftest` → 실검사 순으로 게이트.
- **동기 부여(실증)**: v1.20.46에서 FMEA F1·F2 K-CVD stale 정정 → v1.20.47 V&V S1 동일 stale → 여전히 세션 중 테스트 수 760→773 재-stale 발생. 단발 수정으로는 재발을 못 막아 **클래스 차원의 게이트**로 종결.
- 백엔드 무관(스크립트·CI만)·테스트 스위트 무변경(773 passed 유지).

---

## [v1.20.49] 2026-07-20 — AI 클라이언트 서킷브레이커 (INV-AVAIL-01 P5 해소·HIS 비대칭 종결)

> 아키텍처 불변식 §7 감사의 유일 잔여 non-blocking WARN 해소. 백엔드 전용(웹 무변경·의존성 무추가).

- **문제**: `clients/ai.py`가 서킷브레이커 미배선(read 타임아웃 180s) → AI 서버 장애 시 요청이 3분간 매달림. HIS(`his.py:82` `breaker("his")`)와 **비대칭**. INV-AVAIL-01의 유일 WARN.
- **`clients/ai.py::_request(method, path, **kwargs)`(신규)**: 전 요청의 **단일 진입점** — `breaker("ai")`로 감싸 연속 5xx·연결 예외 시 open(빠른 차단·read 180s 대기 회피). **23개 호출부**(post/get/delete/files/json)를 `self._client.request(...)` 경유로 통일. **4xx는 서버 장애 아님 → 서킷 미트립**(비식별 거부 400 등 정상 응답). `raise_for_status()`는 호출부 유지.
  - `physiology_stream`(context manager)은 진입(raise_for_status) 시점만 서킷 판정(연결 성공=success·진입 실패=failure). `ping()`은 **서킷 미경유**(헬스체크가 서킷 상태와 독립 — 실패가 트립하거나 open이 ping을 막으면 안 됨·HIS.ping 동일).
- **`circuit.py`**: `KNOWN_CIRCUITS = ("his", "ai")` — 첫 호출 전에도 `/metrics`에 `twin_circuit_open{circuit="ai"}` 베이스라인 노출(Prometheus 알람·HIS팀 A1 피드백 사유).
- **R3 선행 리팩터 겸함**: `_request`가 향후 `/v1/chat/completions` 전환·추론 파라미터 고정·OpenAI 응답 파싱의 **단일 변경점** — 23 호출부는 불변. FMEA F26·PCCP §1.2 파라미터 고정 착수 시 이 헬퍼만 수정.
- 테스트 `test_resilience.py`(+7): AI 서킷 등록·5xx open·open 시 HTTP 미발생·예외 기록·**4xx 미트립**·성공 리셋·ping 미경유. 기존 `test_ai_client.py`·`test_knowledge_isolation.py`의 httpx 대역을 `request()` 기반으로 갱신(동작 동일). **773 passed**·ruff clean.
- **read 타임아웃 단축은 미적용**(감사 제안 중): vision/organ-mesh/cardiac-ep는 정당하게 장시간 → 일괄 단축 시 정상 호출 오차단. 엔드포인트별 분리 시 재검토.
- 규제 정합: [FMEA F7](../05-regulatory/fmea-worksheet.md) HIS·AI 양측 서킷 반영 · [불변식 감사 P5](architecture-invariants-audit-baseline.report.md) 해소.

---

## [v1.20.48] 2026-07-19 — README·OVERVIEW 최신화 (식약처 LLM 가이드라인 대응 아크 반영)

> v1.20.46~47 아크를 최상위 문서 버전 헤더·요약에 반영. 문서 전용(런타임 무변경).

- **`README.md`**: 버전 헤더 v1.20.44 → **v1.20.47**. 식약처 LLM 가이드라인 대응 4축 요약(①안전 결함 해소 ②규제 산출물 3종 ③프롬프트 버전 형상관리 ④AI 서버 협의)과 **구조적 강점**(LLM 출력의 의무기록 미도달·정량 임상산출의 LLM 비경유) 명시. 이전 v1.20.44 불변식 감사 하이라이트는 서브히스토리로 정리.
- **`docs/00-PROJECT-OVERVIEW.md`**: 최종 갱신 2026-07-15(v1.20.44) → **2026-07-19(v1.20.47)**. 환자 트윈 절의 **규제 산출물 항목 신설**(SBOM·SOUP 20종·V&V S1~S9+S10·FMEA 26 고장모드·PCCP C1~C4+L1~L6·IEC 62366·CEP) 및 **식약처 LLM 가이드라인 항목 신설**(유형② 판정·구조적 강점·잔여 게이트·협의 이력 링크). 동의 게이트 기술을 "준비(Q2)"→"라이브"로 정정(stale).

### 별건 — 플레이키 테스트 수정 (릴리즈 검증 중 발생·기존 결함)

- **`test_imaging_stage.py::test_token_sign_verify`**: 서명 변조 거부 검증이 토큰 말미 2자를 **무조건 `"00"`으로 치환**해, HMAC 서명이 우연히 `00`으로 끝나는 경우 *변조본 == 원본*이 되어 `verify_token`이 정상 통과 → **assert 실패**. 실측 발생률 **0.40%**(3,000회 중 12회). → 말미가 기존과 **반드시 다른 값**이 되도록 치환하고 `tampered != tok` 선행 단언 추가. 수정 후 5,000회 스퓨리어스 실패 **0건**.
- 본 릴리즈 검증 중 실제로 1회 발현. **CI 게이트의 거짓 red 원인**이라 신뢰도 훼손 요인(플레이키 실패는 "재실행하면 통과"라는 습관을 만들어 진짜 회귀를 가림). 코드 변경 없음(테스트 전용).

---

## [v1.20.47] 2026-07-19 — 규제 산출물 LLM 대응 3종 (FMEA [표7]·V&V [표6]·PCCP [표8]) + 프롬프트 버전 형상관리

> 식약처 LLM 가이드라인 대응 중 **외부 게이트 없이 착수 가능한 트윈 자체 이행분** 일괄 수행. 문서 3종 + 코드 1건.

### 규제 산출물 갱신

- **FMEA `§2.2` LLM 고유 위해 7종 신규 등재(F20~F26)** — 기존 F1~F19는 계수·데이터·인프라 중심이라 LLM 위해가 통째로 미커버였음. **⚠️ 조치 임계(RPN 27) 초과 2건 신규 식별**: **F23 사용자 과신뢰·자동화 편향(RPN 48)** · **F24 데이터 편향(RPN 32)**. 두 항목 모두 원인은 통제 부재가 아니라 **정량 검증 미실시**(D=4) — F23은 사용적합성 평가 미수행, F24는 모델 카드 미수령으로 하위그룹 분석 미실시. 나머지 F20 환각 24·F26 비결정성 24·F21 누락/왜곡 16·F22 맥락 오인식 12·F25 장기대화 4(임상 경로 단일 턴이라 미해당). `§5.1` 조치 계획·선결 조건 표 신설.
  - **구조적 저감 요인을 공통 통제로 명문화**: ①LLM 출력의 **의무기록 미도달**(SBAR 결정론적·SOAP 임상의 작성·MCP writeback 게이트) ②**정량 임상 산출(위험점수 24종·NEWS2·eGFR)의 LLM 비경유**. 이 두 전제가 S를 5가 아닌 3~4로 억제하며, **깨지면 전 항목 재평가 필수**임을 명시. 재평가 트리거 등록(F22 자유서술 노트 투입·F25 멀티턴 임상대화 도입).
- **V&V `S10` LLM 주요기능 성능검증 신설([표6])** — S10-1 재현성·S10-2 요약 충실도·환각·S10-3 groundedness(**②출처 없는 생성 텍스트의 근거 표시 0건은 v1.20.46으로 pass**·①③ 미착수)·S10-4/5는 해당 없음(기능 미제공). **'LLM as a judge' 사용 제한 명문화**(가이드라인 p.22 — 인허가 단독 검증 불가·시판 후 모니터링 보조만).
- **PCCP `§1.1` LLM 구성요소 변경 L1~L6 신설([표8])** — 외부 FM 세대교체·모달리티 확장·제공사/호스팅 변경·RAG DB·추론 파라미터·프롬프트 각각의 중요/경미 판단 기준을 시행규칙 제23조 5사유에 매핑. `§1.2` **선결 조건 4건** 명시(파라미터 고정·모델 버전 기록·프롬프트 버전·성능 기준선) + **"모든 경미 판정은 핵심 성능 허가범위 내 확인 조건부 → 기준선 없으면 전건 중요한 변경"** 논리 명문화. `§1.3` 유형 판정 시 L7 파인튜닝 편입 예고.

### 코드 — 프롬프트 버전 형상관리 (PCCP §1.2 선결 조건 1건 해소)

- **`twin/prompts.py`(신규)**: 시스템 프롬프트 정본 레지스트리 — `narrative@1.0.0`·`narrative-ask@1.0.0`·`persona@1.0.0`. `Prompt` frozen dataclass(name·version·text·purpose·`ref`)·`REGISTRY`·`manifest()`(신청서 §11 기재용). **변경 규약 명문화**(PATCH=문구정리·절차동일→경미 / MINOR=스키마·역할 변경→영향평가 / MAJOR=추론경로 변경→중요한 변경 가능).
- **`routers/patients.py`·`routers/persona.py`**: 인라인 프롬프트 상수 제거 → 정본 참조. 응답 `meta.promptVersion`으로 런타임 추적성 노출(`narrative@1.0.0` 형식). **프롬프트 문자열 동일·동작 무변경**(persona는 f-string→`.format()` 전환, 출력 동일).
- 테스트 `test_prompts.py`(+6): 레지스트리 완결성·SemVer 형식·frozen 불변성·라우터 정본 참조(인라인 재도입 방지)·내러티브 JSON 스키마 강제 계약([표7-2] 통제)·persona 교육용 스코프([FMEA F25] 근거). **766 passed**·ruff clean.

### 별건 정정 (규제 문서 stale)

- **V&V**: S1 상태의 "K-CVD는 계수 게이트(비활성 fail-safe)" → **라이브·preferred**로 정정(v1.15.0~). 총 테스트 304(v1.14.0) → **760** 갱신.
- **PCCP**: §2 회귀 검증 기준 테스트 수 327 → **760**.
- **regulatory README**: FMEA 고장모드 15 → **26**.
- ※ v1.20.46에서 FMEA F1·F2의 동일 K-CVD stale을 정정한 데 이은 **stale 클래스 스윕**. 규제 문서는 코드와 달리 CI가 검증하지 않아 주기 점검 필요.

---

## [v1.20.46] 2026-07-19 — 근거 표시 안전 수정: 출처 없는 LLM 텍스트의 "근거" 승격 제거 (식약처 LLM 가이드라인 [표7-1])

> 식약처 「거대언어모델(LLM) 기반 디지털의료기기 허가·심사 가이드라인」(안내서-1511-01, 2026-06-30) 대조 중 발견한 **트윈 자체 결함** 해소. 백엔드 전용(웹 무변경·의존성 무추가).

- **버그**: `evidence.py::cite()`가 AI 응답에 `sources[]`/`references[]`가 **없을 때** LLM 답변 본문 200자를 `{title: "AI 근거 요약", source: None}`으로 근거 배열에 삽입 → `CdsTab.tsx:111`이 환자 차트에 **`근거: [1] AI 근거 요약`** 으로 렌더. **출처 없는 생성 텍스트가 "근거" 레이블로 임상 화면에 표시**되는 상태. `evidence_enabled` 기본 `True`라 라이브 활성이었음.
- **가이드라인 직결**: [표7-1] 정보 생성 오류 — *"존재하지 않는 '대한감염내과학회 폐렴 치료지침 2023'을 인용하며 치료계획 수립"* 이 첫 번째 위해요인. 위험통제는 *"검증된 DB의 내용을 참조하여 결과를 생성하도록 설계"*.
- **수정**: 답변 본문 폴백 제거 → **출처 부재 시 빈 배열**(카드에서 근거 섹션 생략 — 모듈 docstring이 원래 명시한 설계). 부수적으로 **제목 없는 dict·공백 str 출처 제외**(빈 `[n] ` 렌더 방지). 모듈 docstring에 SaMD 불변식으로 명문화.
- **영향 범위 확인**: `cite()` 소비처 3곳(`narrative`·`narrative/ask`·`handoff?evidence=true`) 전부 표시 전용. **SBAR writeback은 `patient_handoff(...)`를 `evidence` 인자 없이(기본 False) 호출하고 `build_document_reference`도 S/B/A/R만 읽으므로, 근거는 의무기록에 도달하지 않음**(검증 완료 — LLM 출력의 의무기록 미도달 불변식 유지).
- 테스트: `test_cite_no_sources_returns_empty_not_answer_text`(answer/content/text/빈 응답 4종 회귀 고정)·`test_cite_drops_untitled_and_blank_sources` 신설, 구 `test_cite_answer_fallback_when_no_sources` 제거. **760 passed**·ruff clean.

---

## [v1.20.45] 2026-07-15 — README·OVERVIEW 최신화 (불변식 감사·PHI 하드닝 아크 반영)

> 최근 아크(v1.20.39~44)를 문서 버전 헤더·요약에 반영. 문서 전용(런타임 무변경·배포 불요).

- **`README.md`**: 버전 헤더 v1.20.38 → **v1.20.44**(아키텍처 불변식 감사 + PHI 하드닝 하이라이트: INV-TEL-01 BLOCKER 해소·INV-NET-01/AUDIT-01 WARN 하드닝·BLOCKER 0·전체 PASS), 이전 하이라이트(완결성 C3/D2·논문집)를 서브히스토리로 정리.
- **`docs/00-PROJECT-OVERVIEW.md`**: 최종 갱신 2026-07-13(v1.20.27) → **2026-07-15(v1.20.44)**, 불변식 감사·하드닝 요약 + 검토/베이스라인 보고서 링크 추가.

---

## [v1.20.44] 2026-07-15 — 감사 WARN 하드닝 (INV-NET-01 P4 · INV-AUDIT-01 P6)

> §7 감사 베이스라인의 WARN 중 **코드로 착수 가능한 2건 해소**. 나머지 잔여는 운영 세팅 의존(P1 전송경로·mesh 스토리지·채널 allow-list·P2 Cloudflare)과 non-blocking(P5 AI 서킷)뿐. 백엔드 전용.

- **P4 (INV-NET-01 · Apprise 알림 PHI 마스킹)** — `twin/alert_dispatch.py::_safe_text`: 외부 채널 본문에 `scrub()` 적용 → `patient_high_risk`/`patient_risk_deteriorating` message의 가명 `patientRef`(`Patient/{id}`·UUID)를 `<redacted>` 마스킹. W.Channel/레거시(집계만)와 정책 통일 = 전 채널 식별자-free 상향. 심각도·유형·위험수치는 유지(유용성 보존·특정 환자는 트윈 앱에서 인증·감사 후 확인). 회귀 `test_alert_dispatch.py::test_safe_text_scrubs_patient_ref`.
- **P6 (INV-AUDIT-01 · audit_logs append-only)** — `alembic/versions/0005_audit_append_only.py`(신규): Postgres 트리거 `audit_logs_append_only`가 `audit_logs`의 UPDATE/DELETE를 거부(불변 보장). 앱은 INSERT/SELECT만 수행하므로 무회귀. DB 계정·DBA 직접 변조/삭제 차단. sqlite 등 비-Postgres는 dialect 가드로 no-op(테스트는 `create_all` 경유라 무영향). alembic head=0005·라운드트립 검증.
- 검증: **759 passed**(+1) · ruff clean · `alembic upgrade head` sqlite 클린. 배포 시 prod Postgres에 트리거 적용(docker-compose `alembic upgrade head`).
- 감사 결과: 베이스라인 INV-NET-01·INV-AUDIT-01 WARN→HARDENED. **전체 PASS, 잔여 WARN=운영 세팅(P1/P2)·non-blocking(P5)뿐.**

---

## [v1.20.43] 2026-07-15 — 로그 PHI 스크러빙 (INV-TEL-01 BLOCKER 해소)

> 아키텍처 불변식 §7 감사 베이스라인(v1.20.42)에서 식별된 **유일 BLOCKER(INV-TEL-01)**를 해소. 환자 식별자(FHIR Patient ID·DICOM UID)가 uvicorn access log의 URL path나 하류 예외 메시지로 서버 로그에 유출되던 것을 **소스에서 마스킹**. access log는 끄지 않고(운영 관찰성 유지) 식별자만 `<redacted>` 치환. 백엔드 전용.

- **`services/twin/twin/log_scrub.py`**(신규): `scrub()`(`/patients/·/patient/·/ward/` 다음 세그먼트 + `Patient/{id}` FHIR 참조 + UUID + DICOM UID → `<redacted>`) · `AccessLogScrubFilter`(uvicorn.access `args[2]` full-path만 스크럽·AccessFormatter 호환·타 인자 보존) · `MessageScrubFilter`(일반 로거 메시지 스크럽) · `install_log_scrubbers()`(멱등).
- **`main.py`**: lifespan startup에서 `install_log_scrubbers()` 호출(uvicorn 로깅 설정 이후 부착 → `uvicorn.access`·`twin`·`uvicorn.error`·root 핸들러).
- **`errors.py`**: `ext_error`가 `str(e)` 원문 대신 **예외 타입 + 스크럽된 메시지(≤200자)**만 기록.
- 검증: `test_log_scrub.py`(+7·경로/참조/UUID/DICOM-UID 마스킹·access 필터 path만 치환·비식별어 무변경·하류 예외 스크럽) · **758 passed** · ruff clean.
- 감사 결과 갱신: 베이스라인 보고서 INV-TEL-01 FAIL→RESOLVED, **현재 BLOCKER 0건**(잔여 WARN 3종: mesh 클라우드 스토리지·Apprise message·audit 불변성 = §7 P1/P4/P6, 운영 전환 항목).

---

## [v1.20.42] 2026-07-15 — 아키텍처 불변식 명세 검토 보고서 + 프로덕션 세팅 체크리스트

> 하이브리드(Data-Local / Service-Cloud) 아키텍처 기계 검증 명세(외부 문서)를 검토하고, twin 실제 아키텍처 적용성을 평가한 보고서. 문서 전용(런타임 무변경·배포 불요).

- **`docs/02-design/architecture-invariants.md`**(신규·편입): CLI 에이전트용 불변식 명세 10종(INV-PHI/NET/TEL/AVAIL/BIO/AUDIT/TENANT). 검토 대상 원본을 repo로 편입(자립 참조).
- **`docs/04-report/architecture-invariants-review.report.md`**(신규): 검토 보고서.
  - **강점**: 감사 가능 구조(Assertion/Detection/Verify/Pass)·파생 PHI=PHI 정의·사람 결정 승격·BOUNDARY-UNCLEAR 판정.
  - **약점 8건**: Detection이 실행 불가 산문(W1)·cloud/on-prem 이분법이 CDN/서드파티 티어 누락(W3)·INV-AUDIT-01 심각도 불일치(W5)·백업 egress/로컬 IDOR 커버리지 공백(W7) 등.
  - **핵심 적용성 발견**: twin은 단일 온프렘 VM 배포라 문서가 전제한 **별도 클라우드 컨트롤 플레인이 부재** → INV-PHI-01·TENANT-01은 N/A/자명 통과(액면 적용 시 착시). 문서를 "in-boundary vs out-of-boundary"로 재앵커하면 절반은 유효.
  - **F1(전송 경로)**: AI/HIS FHIR/PACS DICOM이 config 기본값에서 공개 `*.example.org` 경유(config.py:48/58/63). **개발 단계 설정**이라 현재 결함 아님 → 실 운영 전환 요건으로 이관.
  - **§7 프로덕션 세팅 체크리스트(P1~P8)**: 실 서비스 전환 시 충족 항목. 실질 작업은 P1(전송 경로 내부 고정)·P2(Cloudflare PHI 격리) 인프라 2건에 집중, 나머지(P3~P6)는 기 보유 통제의 회귀 방지.
- 전제 반영: AI 서버=원내 내부 서버 확정. 현재 개발 환경.

---

## [v1.20.41] 2026-07-15 — 위험 카드 입력 가용성 메시지 공통 컴포넌트 통일(완결성 D2)

> 보완 계획서 D2. 7개 위험 카드가 "산출 중 / 산출 불가 / HIS 데이터모델 대기 / 활력 동의 필요 / 결측→과소평가 / 자동감지" 메시지를 각자 색·문구·⚠ 아이콘 하드코딩 → **공통 `CardNote` 컴포넌트**로 통일(스타일·문구 일관성). 웹 전용·동작 보존(문구 의미 동일·표시 조건 무변경).

- **`components/chart/CardNote.tsx`**(신규): base `CardNote`(tone `muted`=회색·`warn`=앰버+⚠ 자동 접두) + 반복 케이스 프리셋 `Loading`·`Unavailable`(입력 부족)·`HisPending`(HIS 데이터모델 대기)·`ConsentRequired`(활력 동의)·`MissingInputs`(결측→0처리·과소평가)·`AutoDetected`(자동감지). 색 토큰(`--fg-3`/`--risk-med`)·타이포(`--t-cap`) 단일화.
- **7개 카드 리팩터**: Pneumonia·Caprini·Afib·Liver·PE·DVT·Inpatient — 흩어진 인라인 `<div style=...>` 메시지를 `CardNote`/프리셋으로 교체. 일회성 경고(간 FIB-4·APRI 불일치, HIS/트윈 등급 불일치, 미등급)는 base `CardNote tone="warn"`으로 통일.
- 대상 외(의도): `RiskTab` CVD 패널은 이미 공용 `EmptyState` 사용, 출처 문장 내 "자동감지+정정" 서술은 노트가 아님.
- 검증: `CardNote.test.tsx`(+8·문구 통일 회귀 고정)·전체 vitest 50 passed·next build OK.

---

## [v1.20.40] 2026-07-15 — 매뉴얼 알고리즘 인벤토리 MELD 3.0 등재(완결성 C3)

> 보완 계획서(`enhancement-plan-2026-07.md`) 무-외부게이트 백로그 검증·소진 확인. A(근거추적·v1.20.36)·B1/B2(SMART 소비·오염방지 테스트, 기 커버)·C2(검증수준=정본 spec+`riskEvidence.ts` 전 24점수로 충족) 대조 결과, **유일한 실제 갭=C3 매뉴얼 인벤토리에 MELD 3.0 누락**(v1.20.33에서 UNOS 표준 격상했으나 인벤토리 표엔 MELD-Na만 등재). 웹 전용(런타임 무변경).

- **`services/twin-web/app/manual/page.tsx`**: 전체 위험 알고리즘 인벤토리(`ALGOS`) 간질환 행 `FIB-4 · APRI · MELD-Na · Child-Pugh` → **`… · MELD 3.0 · …`** 추가, 출처에 `Kim 2021/OPTN 2023` 병기. `/manual` 해설표가 라이브 점수(정본·`riskEvidence.ts`)와 정합.
- 검증: `riskEvidence.test.ts` 완결성 통과·next build OK(`/manual` 라우트 정상).
- 결론: **무-외부게이트 완결성 작업 소진** — 잔여는 전부 외부게이트(실데이터 전환·HIS 데이터모델·AI/GPU·규제 실행).

---

## [v1.20.39] 2026-07-14 — README 최신화(논문집·근거추적·자체호스팅 반영)

> 최근 아크(근거 추적 완결·의료진 논문집·앱 자체 호스팅+PDF)를 README 버전 헤더·문서 섹션에 반영. 문서 전용(런타임 무변경·배포 불요).

- **`README.md`**: 버전 헤더 v1.20.28 → **v1.20.38**(논문집+자체호스팅+PDF 하이라이트), 구버전 서브히스토리 정리. 문서(PDCA) 섹션에 임상 알고리즘 명세·**논문집** 링크 추가.

---

## [v1.20.38] 2026-07-14 — 임상 논문집 앱 자체 호스팅 + PDF 저장

> 논문집을 비공개 아티팩트 대신 **앱 내 정적 페이지로 자체 호스팅**(`/clinical-papers.html`)하고, 브라우저 인쇄 기반 **PDF 저장** 버튼 추가. 매뉴얼 링크를 앱 내 경로로 교체. 웹 전용.

- **`public/clinical-papers.html`**(신규·생성물): 도메인별 8편 논문을 단일 자립형 HTML로 렌더 — 스티키 목차(33 앵커)·임상 논문 스타일·라이트/다크·모바일 반응형·**우측 상단 「📄 PDF로 저장·인쇄」 버튼**(`window.print()`+인쇄 CSS: 목차 제외·논문별 페이지 브레이크·수식/표 분할 방지).
- **`docs/04-report/clinical-papers/build.py`**(신규): 정본 마크다운 8편 → 위 HTML 생성(재현 가능·마크다운 갱신 시 재실행). 미변환 마크다운 잔재 0 검증.
- **`app/manual/page.tsx`**: 논문집 콜아웃 링크를 비공개 아티팩트 → **앱 내 `/clinical-papers.html`**로 교체(「논문집 열기」+「📄 PDF 저장」 버튼). Docker standalone이 `public/` 복사 → 서빙.
- tsc·next build 통과.

---

## [v1.20.37] 2026-07-14 — 매뉴얼에 임상 알고리즘 논문집 링크 추가

> 의료진 검토용 임상 알고리즘 논문집(도메인별 8편·논문 형태)을 `/manual` 위험 모델 섹션에서 접근 가능하게 노출. 웹 전용.

- **`app/manual/page.tsx`**: "📄 의료진 검토용 임상 알고리즘 논문집" 콜아웃 추가 — 논문 형태(초록·배경·방법[수식]·검증·구현·해석·한계·참고문헌) 설명 + 웹 논문집 링크 + 정본 경로(`docs/04-report/clinical-papers/`) 표기.
- 논문집(커밋 3141241): 각 위험 점수·모델 + 트윈 아키텍처를 계수 전사(날조 없음)로 논문화·인쇄/PDF 최적화. HTML 아티팩트로도 렌더.
- tsc·next build 통과.

---

## [v1.20.36] 2026-07-14 — 근거 추적 완결(A): CVD 다모델·eGFR·NEWS2·종합지수 계산식 노출

> 보완 계획서 A. 위험 카드 7종은 `ⓘ 근거·계산식·출처` 완비(라이브 검증)였으나 **RiskTab 상단 CVD 다모델·신장·종합지수, VitalsTab NEWS2**는 근거 카탈로그 미등재라 토글이 없던 사각을 닫음 → **표시되는데 근거 없는 수치 0**. 웹 전용·정본 명세 전사·vitest 42.

- **`lib/riskEvidence.ts`**: 9개 항목 추가(전부 `clinical-algorithm-spec.md` 정본 전사) — ASCVD 다모델 `kcvd`·`prevent`·`score2ap`·`pce`·`ukpds`, 신장 `egfr`(CKD-EPI 2021)·`kdigo`, `news2`(RCP 2017), `riskindex`(트윈 합성·비공표·투명 가중식 노출).
- **`RiskTab.tsx`**: CVD 주모델+비교모델+종합지수 `EvidenceDetails` 배선(표시 모델→카탈로그 키 매핑)·eGFR/KDIGO 근거 토글.
- **`VitalsTab.tsx`**: NEWS2 근거 토글.
- **`lib/riskEvidence.test.ts`**(신규): 완결성 회귀 — 표시 키 전부 카탈로그 존재 + 모든 항목 필수 필드(제목·계산식·해석·출처) 충족. "표시되는데 근거 없는 수치" 재발 방지.
- **명세 §1.6**: 종합 위험지수(트윈 합성·비공표) 등재 — 계수=임상 가중 설계값(문헌 아님)·투명 노출 목적 명시.
- tsc·next build·vitest 42 통과. 계수 날조 없음(공표점수는 정본 전사·합성지수는 자체 정의 투명 표기).

---

## [v1.20.35] 2026-07-14 — 차트 HIS FHIR 버스트 완화: 브라우저 동시성 제한 (429 근본 처방)

> v1.20.34 429 백오프(흡수)에 이은 **근본 처방** — 차트 로드 시 위험 카드·아바타가 HIS FHIR를 대량 동시 호출하던 버스트를 소스(브라우저)에서 동시성 상한으로 완화. 웹 전용·백엔드 무변경·PHI 캐싱 없음·vitest 40.

- **`lib/limitedFetch.ts`**(신규): 트윈 API 요청 전역 동시성 상한(4)·초과분 큐잉. 요청 자체는 그대로 발생(순서만 제한) → PHI non-storage 원칙 무관. 7개 위험 카드 + 트윈시각화 아바타 fetch를 `limitedFetch` 라우팅 → 동시 HIS FHIR 호출 피크↓ → 429 발생 확률↓.
- 429 백오프(v1.20.34)와 상보: 제한으로 피크를 낮추고·잔여 429는 백오프로 흡수.
- 테스트 +1(10요청 동시 4 상한·전부 완료 드레인).

---

## [v1.20.34] 2026-07-14 — HIS 429 rate-limit 백오프 (트윈시각화 일시 오류 근절)

> 트윈시각화 "외부 서비스 오류"(502) 원인=차트 대량 동시 FHIR 호출이 HIS rate limit(≈600/min) 순간 초과 → 429 → 502. HISClient 429 백오프 재시도로 transient 흡수. 744 passed.

- **HISClient `_authed_get` 429 처리**(신규): 429 응답 시 Retry-After(초)/짧은 백오프(0.4·0.8s·상한 2s)로 **최대 2회 재시도** → transient rate limit 흡수. 401 재인증과 유사. **서킷은 429에 트립 안 함**(서버 장애 아님·rate limit). `_retry_after_s` 헬퍼(Retry-After 초 파싱).
- 원인 진단: 확장(도메인별 위험 카드 7종 + SMART FHIR 소비)으로 차트 로드당 동시 HIS FHIR 호출량↑ → 순간 429. avatar(overview+vitals)가 특히 취약. 단건 재현은 성공(=transient·코드 버그 아님).
- 근본 후속(별도): 차트 FHIR 중복 호출 감소(요청 스코프 dedup·프론트 스태거).
- 테스트 +3(429→재시도 성공·지속 429 반환·서킷 미트립·Retry-After 파싱).

---

## [v1.20.33] 2026-07-14 — 간 도메인: MELD 3.0 (현 UNOS 표준) 격상

> 트윈 MELD-Na(2016)를 현 UNOS 배분 표준 MELD 3.0(2021)으로 격상 — 성별·알부민·상호작용 반영. 741 passed·tsc·vitest 39·next build.

- **`risk/liver.py::meld3`**(신규): MELD 3.0 = round(1.33·여성 + 4.56·ln(bili) + 0.82·(137−Na) − 0.24·(137−Na)·ln(bili) + 9.09·ln(INR) + 11.14·ln(Cr) + 1.85·(3.5−alb) − 1.83·(3.5−alb)·ln(Cr) + 6). 경계 bili/INR/Cr≥1·Cr상한 3.0·Na 125–137·alb 1.5–3.5·상한 40. **계수 다출처(Kim Gastroenterology 2021·uw.edu) 정합 전사**·worked example 검증(여성 23·남성 21)·성별 불명 fail-safe(None).
- **`/patients/{id}/liver-risk`**: MELD 3.0 산출(성별=환자·알부민 재사용) → `meld3`. MELD-Na는 레거시로 병기. 웹 LiverRiskCard MELD 3.0 primary·MELD-Na(2016·레거시) 표기. 근거 카탈로그·명세 문서 갱신.
- 테스트 +2(MELD 3.0 worked example·fail-safe).

---

## [v1.20.32] 2026-07-14 — 트윈시각화: 연결 시스템(장기 커플링) 흐름 (기획 Phase 3 완결)

> 신체지도 위험 내비 기획의 마지막 항목(§4-E) — 트윈 0D/생리 모델의 문서화된 장기 커플링을 흐름으로 시각화. 웹 전용·백엔드 무변경·vitest 39.

- **`ConnectedSystems` 컴포넌트**(신규): 트윈시각화 탭(`TwinVizTab`)에 "연결 시스템(장기 커플링)" 카드 — 트윈이 장기를 독립이 아닌 상호 연결로 모델링함을 흐름도로: ①신장(eGFR)→약물 동태(PK)→심혈관 ②대사(혈당)→심혈관 ③호흡→순환(산소 전달). 각 노드에 라이브 값(eGFR·SpO₂·심박) 주석.
- **사실 기반 원칙**: werub-physio-v1 R1 커플링·organ.py 0D 모델의 **문서화된 연결만** 표현(임의 임상 연결 날조 금지·SaMD). 참고용·임상 판단 대체 아님. 근거 `docs/00-TECH-FOUNDATIONS.md`.
- 테스트 +1(3 커플링·라이브 값·면책 렌더).

---

## [v1.20.31] 2026-07-13 — 수치별 근거 추적: 인라인 계산식·출처·검증예 (매뉴얼 넘어 카드에)

> 매뉴얼 정적 표시를 넘어, 각 위험 수치에서 그 근거(계산식·해석·권위 출처·worked example)를 인라인 추적. 웹 전용·백엔드 무변경·vitest 38.

- **근거 카탈로그**(`lib/riskEvidence.ts` 신규): 13개 위험 점수의 계산식·해석·권위 출처·검증예(worked example)를 구조화(clinical-algorithm-spec.md 미러). CHA₂DS₂-VASc·HAS-BLED·Padua·Caprini·Wells PE/DVT·KDIGO AKI·AWOL·FIB-4·APRI·MELD-Na·Child-Pugh·CURB-65.
- **`EvidenceDetails` 컴포넌트**(신규): 카드에 "ⓘ 근거·계산식·출처" 접이식 → 계산식·해석·출처(저자·저널·연도)·검증예 + 정본 명세 참조. 7개 위험 카드 전부 배선(수치별 근거 추적).
- 테스트 +3(근거 카탈로그 연도·계산식·렌더·미존재 처리).

---

## [v1.20.30] 2026-07-13 — 매뉴얼: 임상 알고리즘 명세 참조 + 전체 알고리즘 인벤토리

> `/manual` 위험 모델 섹션을 전 도메인으로 확장 — 9개 위험 도메인의 점수·권위 출처 인벤토리 표 + 출처 추적 명세(`clinical-algorithm-spec.md`) 참조. 웹 전용·백엔드 무변경.

- **매뉴얼 확장**(`app/manual/page.tsx`): 심혈관 중심이던 위험 모델 해설을 "위험 모델·알고리즘(출처 추적)"으로 확장. **전체 위험 알고리즘 인벤토리** 표 추가(심혈관·신장·심방세동·VTE·입원섬망·간·폐렴 도메인 × 점수 × 권위 출처) + 상세 명세 문서 참조(계산식·컷오프·worked example·구현·검증 수준은 `docs/02-design/clinical-algorithm-spec.md`).
- 계수 날조 금지·참고용 결정지원 원칙 표기.

---

## [v1.20.29] 2026-07-13 — 위험평가 UX: HIS 데이터 신선도 배지 (기획 Phase 3) + R3 심장메시 E2E

> 신체지도 위험 내비 기획 Phase 3(일부) — HIS 계산값(Child-Pugh) 소비를 **측정 시각 배지**로 가시화(임상 신뢰). + #2 CT 정합 해소의 payoff로 AI R3 정밀 심장 메시 실환자 CT E2E 검증. 739 passed·tsc·vitest·next build.

- **데이터 신선도 배지**: `_his_childpugh`에 `asOf`(최신 effectiveDateTime·`_obs_latest_ts`) 추가 → `LiverRiskCard` HIS Child-Pugh 행에 "측정 {날짜}" 표기. HIS 계산값이 며칠 전일 수 있음을 명시(오독 방지).
- **AI R3 정밀 심장 메시 E2E 검증**(#2 payoff·코드 무변경): #2로 언락된 P2026-0008 실 133슬라이스 CT(…243287)로 `stage_ct`(CT→NIfTI)→`cardiac-ep`(ep-682ab01f07f4) segmenting→done→**mesh_url(_LAT glTF)+12-lead ECG(fs500)** 생성 확인. #2 목적(정밀 심장 메시) 실환자 CT 실증 완결.
- 테스트: asOf 신선도 단위 assertion.

---

## [v1.20.28] 2026-07-13 — 위험평가 UX: 신체지도 위험 오버레이 + 클릭 내비 (기획 Phase 2)

> 신체지도 위험 내비게이션 기획 Phase 2 — 각 위험 카드의 최고위험 밴드를 수집해 **존별 색상 + 클릭형 신체 지도**로 시각화. 웹 전용·백엔드/의존성 무변경·vitest 35.

- **밴드 수집**(`lib/riskBand.ts` 신규): 상이한 밴드 어휘(low/moderate/intermediate/high/highest/likely/none)를 심각도·3단계(low/med/high)로 통일(`severity`·`maxBand`·`toLevel`·`levelColor`). 7개 위험 카드에 `onBand(bandKey, band)` 추가 → RiskTab이 존별 최고위험 산출(심혈관·대사=주모델 범주).
- **신체 지도 오버레이**(`BodyMap`): 인체 실루엣 SVG + 6존 핫스팟(입원·전신[머리]·폐호흡[상흉부]·심방세동·심혈관[심장]·간[복부]·혈관VTE[하지]) — **존 최고위험 밴드 색 오버레이** + **클릭/키보드 → 해당 존 scrollIntoView 점프**(role=button·aria-label). 장기 클릭 = 위험 도메인 내비게이터.
- **앵커 내비 색 점**(Phase 1b): 존 앵커 칩에 존별 최고위험 밴드 색 점 → 한눈에 고위험 존 인지.
- **원칙**: 의미론적 위험 색만(액센트 분리)·SF 연출 배제·`prefers-reduced-motion` 준수. vitest +1(신체지도 SVG·존 클릭 영역).

---

## [v1.20.27] 2026-07-13 — 위험평가 UX: 신체지도 존 앵커 내비 (기획 Phase 1)

> Human Odyssey UX 분석 기반 신체지도 위험 내비게이션 기획(`body-map-risk-navigation.plan`)의 Phase 1. 9개 위험 도메인이 7+ 카드로 선형 스택되던 것을 **6개 신체 존으로 그룹핑 + 고정 앵커 내비**로 조직화. 웹 전용·백엔드/의존성 무변경·vitest 34.

- **위험평가 탭 존 앵커 내비**(`RiskTab.tsx`): 상단 고정(sticky) 앵커 바 — **심혈관·대사 · 심방세동 · 폐·호흡 · 간 · 혈관·VTE · 입원·전신** 6존. 클릭 → 해당 존 `scrollIntoView`(비선형 점프·`scrollMarginTop` 앵커 오프셋). 선형 스크롤 탐색 부담 해소.
- **존 그룹핑**: 기존 카드를 신체 시스템 존 섹션(`id` 앵커)으로 재조직 — 심혈관·대사(ASCVD 다모델+eGFR/CKD)·심방세동·폐호흡(CURB-65+Wells PE)·간(FIB-4/APRI/MELD/Child-Pugh)·혈관VTE(DVT+Caprini)·입원전신(Padua/AKI/섬망). 카드 컴포넌트·콘텐츠 무변경(레이아웃만).
- **원칙**: 정보설계(신체지도 조직화·공간 내비)만 이식·SF 연출 배제(SaMD 신뢰)·라이트 POMR 테마 유지. vitest +2(6존 렌더·CVD 존 카드 포함).
- 후속(Phase 2): 아바타 위험 오버레이+클릭 내비 · (Phase 1b) 존별 최고위험 밴드 점.

---

## [v1.20.26] 2026-07-13 — SMART FHIR 연동 완결: 정본 코드↔시스템 계약 고정

> HIS가 E2E 완결 확인 + 정본 Observation 코드↔시스템 레퍼런스 확정. 트윈 구현이 정본과 완전 일치(E2E 라이브 검증) — 코드 수정 불요, 계약을 주석·테스트·HANDOFF로 고정(드리프트 방지). 739 passed·ruff.

- **정본 계약 고정**: `patients.py` SMART 헬퍼에 HIS 확정 코드↔시스템 레퍼런스 주석(GCS 9269-2·ACVPU 80288-4·childpugh score/class·hepatic ascites/meld·device central-line·procedure). HANDOFF에 정본 표 + 연동 완결 기록.
- **테스트 강화**(외부 계약 회귀 방지): child-pugh-class = valueCodeableConcept(실 형식)·ACVPU 5값 열거(ALERT만 비착란·CONFUSION/VOICE/PAIN/UNRESPONSIVE→착란).
- **확인**: E2E가 잡은 2건(최신값 선택·시스템 2분리)은 둘 다 트윈측 사전배선 정정·HIS 코드 정상. 간성뇌증 HIS 미보유 확정. 후순위(혈전성향·이동성·granularity·severity) 합의.

---

## [v1.20.25] 2026-07-13 — SMART Child-Pugh 시스템 문자열 정정 (E2E 실측)

> prod E2E(v1.20.24 활성화)서 Child-Pugh 파싱 실패 발견 → 실 데이터 대조로 시스템 문자열 정정. 738 passed·ruff.

- **시스템 2분리 정정**: HIS 회신의 "system `urn:hospital-run:childpugh/hepatic`"은 실제로 **두 시스템** — `child-pugh-score/class`=`urn:hospital-run:childpugh` · `ascites/meld-score`=`urn:hospital-run:hepatic`. 사전배선의 단일 시스템 추정이 틀려 파싱 None → 정정. **간성뇌증은 HIS 미보유 확정**(encephalopathy=None). 실 d00003=Child-Pugh 7/B·MELD 14·시계열 46 obs(최신 선택 검증).
- 교훈: 사전배선의 코드/시스템 문자열은 **E2E 실측 전까지 미검증** — 활성화 직후 실 데이터 대조 필수.
- 테스트 시스템 문자열 정합(단위·엔드포인트).

---

## [v1.20.24] 2026-07-13 — SMART FHIR E2E 활성화 + 최신값 선택 하드닝

> v1.20.23 credential 주입 → prod E2E 검증(테스트 환자 d00003 Child-Pugh 7/B/MELD14·d0000f 의식 ALERT·d00708 CVC·토큰 유효). E2E서 발견한 시계열 다중 노출 대응. 738 passed·ruff·tsc·vitest 32·next build ok.

- **최신값 선택 하드닝**(`_obs_coded_value`): HIS Observation이 **시계열 다중 노출**(effectiveDateTime 포함) → 첫 매치가 아닌 **effectiveDateTime 최신값** 선택(Child-Pugh·GCS·CVC 등 stale 값 방지). `_obs_value_of` 추출 헬퍼 분리.
- **prod E2E 검증**: SMART 토큰 발급(3600s·600/min)·Child-Pugh/GCS/CVC read 200·스코프 승인. FHIR id 형식 `00000000-0000-4000-a000-000000d0000X`.
- 테스트 +1(최신값 선택).

---

## [v1.20.23] 2026-07-13 — SMART FHIR 활성화: SmartClient 발급 + 중심정맥관 소비(#447)

> HIS가 트윈 SmartClient 발급(블로커 해소) + 중심정맥관 노출(#447·HAI 감시) + 수술시간(performedPeriod end) 확인. 트윈 CVC 소비 추가 + credential 주입 활성화. 737 passed·ruff·tsc·vitest 32·next build ok.

- **중심정맥관 소비**(`_his_central_line`·신규): HIS #447 Observation `code=central-line`(system `urn:hospital-run:device`) → Caprini `central_venous_access`(2점) 자동. ⚠ 출처=HAI 감시라 감염감시 대상 라인만(전체 CVC 아님)·응답/카드 note 명시. caprini-risk에 SMART Observation 페치 추가.
- **수술시간 파생 확인**: HIS Procedure.performedPeriod에 종료시각 포함 확인(완료 수술 채움) → v1.20.22 마취시간>45분 대수술 파생 검증됨.
- **간성뇌증 등급 = 정정(미보유 확정)**: HIS는 뇌증 등급을 개별 저장 안 함(InternalMedicineExam에 childPughScore/Class·ascites·INR만·뇌증은 점수 합산) → 신규 모델 필요·수요 시 협의. 트윈은 HIS 계산 child-pugh-class를 권위로 소비하므로 실무 영향 낮음.
- **활성화**: HIS 발급 SmartClient(system/*.read) credential을 prod `.env` 주입(`HIS_SMART_READ_CLIENT_ID/SECRET`·미커밋) → SMART read 라이브. 아키텍처 합의(HIS Child-Pugh/MELD authoritative·effectiveDateTime 최근성)·혈전성향/이동성 후순위 합의.
- 테스트 +2(central-line 헬퍼·엔드포인트).

---

## [v1.20.22] 2026-07-13 — SMART FHIR 사전배선: HIS #9~12 소비(Child-Pugh·GCS/ACVPU·Procedure)

> HIS가 SMART FHIR 채널 구현·배포(PR#445) → 트윈 소비 **사전배선**(env-gated·SmartClient 발급 대기). credential 주입 시 plug-and-play·미설정 시 무영향(기존 서비스-Bearer FHIR 불변). 735 passed·ruff·tsc·vitest 32·next build ok.

- **SMART Backend Services 읽기 채널** `HISClient.smart_fhir_search`(신규): `client_credentials`(system/*.read) 토큰(`his_smart_read_client_secret` 설정 시 활성·별도 캐시)으로 `his_fhir_public_base` FHIR read. secret 미설정 → None(비활성·기존 `/api/v1/auth/login`→`/fhir/R4/*` 경로 무영향). config +3(client_id/secret/scopes).
- **소비 배선**(HIS 계산값 우선 소비): ① **Child-Pugh**(liver-risk): HIS 계산 `child-pugh-score/class·ascites·meld`(system `urn:hospital-run:childpugh/hepatic`) authoritative 소비 + ascites 등급으로 트윈 파생 완성 + **불일치 판정**(`childPughHis`·`childPughMismatch`). ② **GCS/ACVPU**(pneumonia): LOINC 9269-2·80288-4 → CURB-65 착란 자동(GCS<15 또는 ACVPU≠Alert). ③ **Procedure**(caprini·pe): 최근 수술 감지 + **마취시간>45분 파생**(performedPeriod end)→ Caprini major_open_surgery(2점)·Wells 부동/수술(1.5점).
- **웹**: LiverRiskCard HIS 권위 Child-Pugh 행+불일치 경고, CapriniRiskCard·PeRiskCard 최근 수술 자동감지 표기.
- **미보유(HIS 데이터모델 대기)**: 혈전성향 패널·CVC/Device·수술 granularity(단 마취시간 파생으로 우회)·Condition severity(단 HIS Child-Pugh로 우회)·간호 이동성.
- 테스트 +9(SMART 헬퍼 4·토큰 게이트/캐시 2·엔드포인트 소비 3).

---

## [v1.20.21] 2026-07-13 — 임상 입력 소싱: HIS 게이트 발행 + Condition 자동감지 사전배선

> 신규 점수의 임상 입력을 **트윈 입력 UI로 캡처하지 않고 HIS에서 소싱**(분리형 소비자 원칙·그림자 기록 방지). 아키텍처 검토 후 HIS 게이트 발행 + 무-HIS 즉시 가능분 사전배선. 726 passed·ruff·tsc·vitest 32·next build ok.

- **검토 문서** `docs/01-plan/clinical-input-sourcing-review.md`: 입력 항목을 FHIR 리소스로 분류(Observation/Procedure/Condition+등급/게슈탈트) → 트윈 입력 UI는 아키텍처 위반(그림자 기록·SaMD 문서 우려), HIS 노출→트윈 소비가 정본(#7/#8 패턴).
- **HIS 게이트 발행** `docs/HANDOFF.md` #9~12: ⑨ **Procedure 노출**(최대 언락·Caprini 수술/시술·Wells 부동) ⑩ 혈전성향 검사 패널(Caprini 3점) ⑪ 정신상태/GCS·복수/간성뇌증 등급 코딩 ⑫ 간호 이동성 플래그(후순위).
- **트윈 사전배선(무-HIS·소비중 Condition)**: **복수·간성뇌증·급성 착란 자동감지**(문제목록) — ① Child-Pugh: 복수/뇌증 감지 시 등급 미입력이면 **과소평가 경고**(`childPughDetected`·`childPughUngraded`·silent none 가정 방지) ② CURB-65: 착란 자동 반영(`confusionAutoDetected`). liver-risk·pneumonia-risk에 Condition 페치 추가. 등급은 여전히 임상 확인(HIS #11 severity 도래 시 자동)·behavior-preserving.
- **웹**: LiverRiskCard 복수/뇌증 감지 경고, PneumoniaRiskCard 착란 자동감지 표기.
- 테스트 +2(복수/뇌증 감지·등급 경고, 착란 자동감지).

---

## [v1.20.20] 2026-07-13 — VTE 도메인 완결: Caprini (외과 VTE 예방)

> 남은 순수 코드 후보 마무리 — Padua(내과)에 이은 **Caprini(외과 VTE 예방)**. VTE 도메인 완결(내과 Padua + 외과 Caprini + 진단 Wells PE/DVT). 724 passed·ruff·tsc·vitest 32·next build ok.

- **`risk/inpatient.py::caprini_vte`**(신규): Caprini RAM 2005(Caprini Dis Mon 2005). 가중 인자 합 — 1점(나이41–60·소수술·정맥류·IBD·다리부종·BMI>25·급성MI·CHF·패혈증·폐질환·COPD·와상·임신/피임/유산) · 2점(나이61–74·대수술·악성종양·72h와상·석고·중심정맥관) · 3점(나이≥75·과거VTE·**가족력 VTE**·Factor V Leiden·프로트롬빈20210A·루푸스항응고·항카디오리핀·호모시스테인·HIT·기타 혈전성향) · 5점(관절치환·골절·뇌졸중·다발외상·척수손상). 층화 0–1 저·2 중·3–4 고·≥5 최고. **원 2005 표 다출처 정합 전사**(MDCalc 추출의 가족력=1점 오류를 txtrial PDF·StatPearls·검색 종합으로 3점 정정). 결측 인자 표면화(unknownFactors·과소평가 방지).
- **`/patients/{id}/caprini-risk`**(신규): 나이·BMI 자동 + 문제목록 자동감지(악성종양·과거 VTE·CHF·COPD·폐질환·MI·뇌졸중·IBD·정맥류·혈전성향·단어경계) + 수술/응고/부동 인자는 `factors` query. 온디맨드·미저장·감사.
- **웹**: 위험평가 탭 `CapriniRiskCard`(점수·위험군·나이/BMI/인자 분해·자동감지·미포함 인자 경고).
- 테스트 +3(Caprini 가중·밴드·unknown 2 + 엔드포인트 1).

---

## [v1.20.19] 2026-07-13 — 도메인 완성: Wells DVT + Child-Pugh

> "지금 가능한" 순수 코드 후보 마무리 — **VTE 진단 도메인**(PE에 이어 DVT) + **간 예후 등급**(MELD-Na 상보) 완성. 721 passed·ruff·tsc·vitest 32·next build ok.

- **`risk/wells.py::wells_dvt`**(신규): Wells DVT(Wells Lancet 1997·NEJM 2003). 각 +1(대체진단만 −2): 활동성 암·하지 마비/부동·최근 와상/대수술·심부정맥 압통·다리 전체 부종·종아리 >3cm·함요부종·측부정맥·과거 DVT. 3단계(저≤0/중1–2/고≥3)+2단계(<2 unlikely/≥2 likely). worked example·경계 검증.
- **`risk/liver.py::child_pugh`**(신규): Child-Pugh 간경변 등급(Pugh 1973). bili<2/2–3/>3·alb>3.5/2.8–3.5/<2.8·INR<1.7/1.7–2.3/>2.3·복수·간성뇌증(각 1–3). Class A(5–6)·B(7–9)·C(10–15)·1년 생존 ~100/80/45%·주술기 사망 10/30/70–80%(StatPearls). worked example·임계 경계 검증.
- **`/patients/{id}/dvt-risk`**(신규): 문제목록 자동감지(악성종양·과거 DVT·`_VTE_KW` 재사용)+임상 항목 query. **`/patients/{id}/liver-risk`**: Child-Pugh 추가(**혈청 알부민 자동추출**+오염 방지[마이크로알부민·ACR 배제·`_ANALYTE_EXCLUDE` 확장]+복수/뇌증 query 등급).
- **웹**: `DvtRiskCard`(신규·위험평가 탭)+`LiverRiskCard`에 Child-Pugh 등급 행.
- 테스트 +7(Wells DVT 2·Child-Pugh 3 + 엔드포인트 DVT·Child-Pugh 2).

---

## [v1.20.18] 2026-07-13 — 공표 점수 확장: 폐색전 사전확률 (Wells PE)

> 공표 점수 확장 트랙 계속 — 트윈 미커버 **정맥혈전색전(VTE) 진단 확률** 도메인 신설. D-dimer/영상 결정 전 사전확률. 714 passed·ruff·tsc·vitest 32·next build ok.

- **`risk/wells.py`**(신규): **Wells PE**(Wells Ann Intern Med 2000·고정 가점·피팅 계수 없음). 임상 DVT 징후 3·PE 최우선 진단 3·HR>100 1.5·부동/수술(≤4주) 1.5·과거 PE/DVT 1.5·객혈 1·활동성 암 1(max 12.5). 3단계(저 0–1/중 2–6/고 ≥7) + 2단계(≤4 PE 낮음→D-dimer 음성 시 배제·>4 PE 높음→영상). worked example·경계 검증·fail-safe.
- **`/patients/{id}/pe-risk`**(신규): 문제목록 자동감지(악성종양·과거 VTE·단어경계·`_VTE_KW` 재사용)+활력(HR>100) twin_vitals 동의 게이트+임상 항목(징후·최우선 진단·부동·객혈) query 입력. 온디맨드·미저장·감사.
- **웹**: 위험평가 탭 `PeRiskCard`(3단계 밴드·2단계 PE likely/unlikely·권고·자동감지·동의 안내).
- 테스트 +5(Wells 모듈 3 + 엔드포인트 자동감지·동의게이트 2).

---

## [v1.20.17] 2026-07-13 — 간 도메인 보강: APRI(섬유화 이중 마커)

> v1.20.15 간질환 위험(FIB-4·MELD-Na)에 **APRI** 추가 — FIB-4와 병용한 섬유화 이중 마커(가이드라인 비침습 2검사 권장·일치도로 신뢰도 상승). 이미 추출하는 AST·혈소판만 사용(추가 데이터 0). 709 passed·ruff·tsc·vitest 32·next build ok.

- **`risk/liver.py::apri`**(신규): APRI = (AST[IU/L] / AST 정상상한[40]) / 혈소판[10⁹/L] × 100. 피팅 계수 없는 순수 산술(Wai Hepatology 2003·WHO 간염 지침). 컷오프 <0.5 유의섬유화 배제 · 0.5–1.5 미결정 · >1.5 유의섬유화(>2.0 간경변 시사). worked example 검증·fail-safe(0 나눗셈 방지).
- **`/patients/{id}/liver-risk`**: APRI 산출 추가(AST·혈소판 재사용) + **FIB-4·APRI 섬유화 선별 일치도**(`fibrosisConcordant`) — 불일치 시 2차 검사 권장.
- **웹**: `LiverRiskCard`에 APRI 밴드 행 + 불일치 경고.
- 테스트 +4(APRI worked example·fail-safe 2 + 엔드포인트 APRI/일치도 assertion).

---

## [v1.20.16] 2026-07-13 — 공표 점수 확장: 폐렴 중증도 (CURB-65)

> 공표 점수 확장 트랙 계속 — 트윈 미커버 **호흡기 감염 중증도** 도메인 신설. 입원/ICU 결정지원. 707 passed·ruff·tsc·vitest 32·next build ok.

- **`risk/pneumonia.py`**(신규): **CURB-65**(지역사회획득폐렴 CAP·Lim Thorax 2003). 각 1점(max 5): 착란·요소↑(BUN>19mg/dL 또는 urea>7mmol/L)·호흡수≥30·SBP<90 또는 DBP≤60·나이≥65. 위험군(MDCalc): 0–1 저(30일 사망 ~1.5%·외래)·2 중(~9.2%·입원/관찰)·≥3 고(~22%·입원·4–5 ICU). 권위 출처 전사·worked example 검증·fail-safe(나이 부재→None). **결측 항목(활력/BUN)은 0 처리하되 `missingInputs`로 과소평가 가능 표면화**(위험한 방향 방지).
- **`/patients/{id}/pneumonia-risk`**(신규): BUN 자동 추출(`urea nitrogen`/`bun`·단어경계·mmol/L urea와 단위 구분)+활력(RR/SBP/DBP) twin_vitals 동의 게이트(consent_required면 override 필요)+나이 자동. 착란은 임상 입력(query). 온디맨드·미저장·감사.
- **웹**: 위험평가 탭 `PneumoniaRiskCard`(점수·위험군·30일 사망률·처분·결측 경고·동의 안내).
- 테스트 +7(curb65 모듈 5 + 엔드포인트 자동추출·동의게이트 2).

---

## [v1.20.15] 2026-07-13 — 공표 점수 확장: 간질환 위험 (FIB-4 · MELD-Na)

> 품질 하드닝 트랙 종료 후 **공표 점수 확장 트랙**(플레이북 최대 광맥) 재개. 트윈이 안 다루던 **간(肝) 도메인**을 검사값 자동 계산 공표 점수로 신설 — CVD/CKD/AF/입원에 이은 무의존 확장. 700 passed·ruff·tsc·vitest 32·next build ok.

- **`risk/liver.py`**(신규): **FIB-4**(간섬유화 F3–F4 선별·`(나이×AST)/(혈소판×√ALT)`·피팅 계수 없는 순수 산술·NAFLD 컷오프 1.3/2.67·≥65세 2.0 보정) + **MELD-Na**(말기 간질환 중증도·3개월 사망위험·`0.957·ln(Cr)+0.378·ln(bili)+1.120·ln(INR)+0.6431`·×10·Na 보정·상한 40). 계수 권위 출처 전사(Sterling 2006·AGA 2021·Kamath 2001·Kim 2008/OPTN 2016·Wiesner 2003)·**worked example 검증**(MELD-Na bili3.0·INR1.5·Cr1.2·Na130 → base 17 → 22·사망률 19.6%)·fail-safe(입력 부족→None).
- **`/patients/{id}/liver-risk`**(신규): 검사값 자동 추출(AST·ALT·혈소판·총빌리루빈·INR·혈청 Na·혈청 Cr)+query 오버라이드. **오염 방지 매칭 적용**(총빌리루빈=직접/간접 제외·혈청 Na=요 제외·AST=gastrin 등 단어경계·혈청 Cr=`_serum_cr_obs`) — v1.20.12~14 하드닝 인프라 재사용. 온디맨드·미저장·감사.
- **웹**: 위험평가 탭 `LiverRiskCard`(FIB-4 밴드·MELD-Na 점수·3개월 사망률·출처·입력 부족 안내).
- 테스트 +8(liver 모듈 worked example 6 + 엔드포인트 자동추출/오염배제·입력부족 2).

---

## [v1.20.14] 2026-07-13 — 품질 하드닝: 분석물질 오염 스윕 종결 (TgAb→triglyceride)

> v1.20.12~13 오염 클래스 **최종 스윕** — 남은 `_obs_value`/`_obs_series` 키·타 파일 관측 매칭 전수 점검. 692 passed·ruff clean. 백엔드 전용.

- **🔴 잠복 안전 수정 — triglyceride 오염**: **티로글로불린 항체("Thyroglobulin Ab (TgAb)")**가 `tg` 부분매칭으로 triglyceride로 오인 추출(12.5 등) → K-CVD 남성식 위험 왜곡. `tg`를 `_ANALYTE_WB`(단어경계)에 추가 → "TgAb"는 배제(`\btg\b` 미매칭), 진짜 "TG"/"TG, serum"/"Triglycerides"는 유지. 회귀 assertion 추가.
- **스윕 결과(오염 클래스 소진)**: 안전 임계 분석물질 키 전수 확인 — creatinine(v1.20.12)·hdl/ldl/microalbumin(v1.20.13)·**tg(본 릴리즈)** 결선. hba1c/a1c·total chol·bmi는 저위험(흔한 오염원 없음·과대추정=안전 방향). `smoker`(SNOMED 코드)·`synthea`(LOINC 코드)는 코드 기반이라 견고(텍스트 부분매칭 아님). 조건 키워드(`_AFIB_KW`·`_VTE_KW`)는 단어경계+오버라이드+과감지 안전 방향.

---

## [v1.20.13] 2026-07-13 — 품질 하드닝: 분석물질 부분문자열 오염 안전 수정 (지질·알부민)

> v1.20.12(크레아티닌 오염)와 **같은 결함 클래스** — 느슨한 부분문자열 매칭이 근연 분석물질을 오인 추출. 스윕에서 3건 추가 발견·수정. 692 passed·ruff clean. 백엔드 전용(웹 무변경·의존성 무추가).

- **🔴 잠복 안전 수정 — 지질/알부민 오염**: `_obs_value/_obs_series`의 naive 부분문자열 `in` 매칭이 근연 분석물질을 오인 —
  - **HDL ← "Non-HDL Cholesterol"**(155 대신 45): HDL은 심혈관 **보호인자** → 거짓 고 HDL이 ASCVD/PREVENT/K-CVD 위험을 **과소평가**(거짓 안심 → 과소치료 방향). Non-HDL은 거의 모든 지질 패널에 포함되는 상시 검사라 실데이터 노출 시 광범위 발화.
  - **LDL ← "VLDL Cholesterol"**(28 대신 130): 거짓 저 LDL·지질 트렌드 왜곡.
  - **Microalbumin ← "Microalbumin/Creatinine ratio"**(320 mg/g 대신 40 mg/L): K-CVD 요단백·KDIGO 알부민뇨 병기 오염.
- **수정**: 분석물질 이름 매칭 중앙화 `_name_matches` — 오염원 명시 배제(`_ANALYTE_EXCLUDE`: 비-HDL·ACR 비) + 지질 약어 단어경계 매칭(`_ANALYTE_WB`: hdl/ldl·VLDL 내부 부분매칭 차단). `_obs_value`·`_obs_series` 양 경로 적용 → `_factors`(위험투영)·`patient_labs_series`(트렌드) 동시 정정. 진짜 명칭 변형(HDL-C·Direct LDL 등)은 유지·데모 무회귀.
- **회귀 테스트 +1**: 근연 분석물질 오염 배제(HDL/LDL/microalbumin·오염원 단독 시 None·명칭 변형 매칭).

---

## [v1.20.12] 2026-07-13 — 품질 하드닝: 혈청 크레아티닌 오염 안전 수정 (거짓 AKI/CKD 방지)

> 최신 임상 모듈(v1.20.9~11) 정밀 리뷰 — 계수 정확성은 공표 출처·worked example 대조 확인(견고), 커버리지는 신규 모듈 이미 96~100%. **결함 발굴 리뷰**로 잠복 안전 결함 1건 발견·수정. 691 passed·ruff clean. 백엔드 전용(웹 무변경·의존성 무추가).

- **🔴 잠복 안전 수정 — 크레아티닌 오염**: `_obs_series/_obs_value(obs, "creatinine")`의 느슨한 부분문자열 매칭이 **요크레아티닌**(mg/dL·~50–300)·**ACR**("Albumin/Creatinine ratio")·**크레아티닌 청소율**을 혈청 크레아티닌으로 오인 → **거짓 AKI Stage 3 "high"**(허위 중증 경보) 및 **거짓 중증 CKD/eGFR**. 코드베이스의 기존 `_urine_creatinine` 헬퍼가 데이터에 요크레아티닌 실재를 방증. 데모 데이터엔 부재라 잠복, **ACR/실데이터 전환 시 발화**(#8 ACR 게이트).
- **수정**: 혈청 크레아티닌 판별 중앙화 — `_is_serum_creatinine`/`_serum_cr_obs`(요Cr[text/LOINC 2161-8·2162-6]·ACR·청소율 배제). 영향 3지점 모두 적용: eGFR/CKD 위험투영(`_factors`)·AKI 병기(`inpatient_risk`·v1.20.11)·검사 시계열 트렌드+파생 eGFR(`patient_labs_series`). 데모 데이터(순수 "Creatinine")는 no-op → 무회귀. 재현·검증: 거짓 AKI 제거(Stage 0)+진짜 AKI 유지(1.0→2.4 Stage 2).
- **회귀 테스트 +3**: AKI 오염 방지(엔드포인트)·혈청 판별 술어(단위)·CHA₂DS₂-VASc intermediate 밴드(ESC 2020 Class IIa 결정 분기·미커버였음). `afib.py`·`inpatient.py` **100% 커버리지**.

---

## [v1.20.11] 2026-07-06 — 입원 위험 점수 확장 (VTE · 급성신손상 · 섬망)

> AF(v1.20.10)에 이어 **같은 광맥**(트윈 미커버 조건의 공표 점수·무의존) 결선 — 예방부터 섬망까지. 688 passed·ruff·tsc·vitest·next build ok.

- **`risk/inpatient.py`**(신규): **Padua**(VTE·내과 입원·Barbar 2010·≥4 고위험→약물 예방 권장) + **KDIGO AKI 병기**(2012·크레아티닌 1.5×/2×/3×·0.3/4.0mg/dL·**만성 안정 고Cr 오탐 방지**[급성 성분 필요]) + **AWOL**(섬망·Douglas 2013·4항목·발생률 2/4/14/20/64%). 권위 출처 전사·worked example 검증.
- **`/patients/{id}/inpatient-risk`**(신규): 문제목록 자동감지(암/심부전/감염 등·단어경계) + **크레아티닌 시계열로 AKI 자동 병기**(baseline=최소·current=최신) + 오버라이드(거동/외상수술/인지항목). 온디맨드·미저장·감사.
- **웹**: 위험평가 탭 `InpatientRiskCard`(VTE·AKI·섬망 밴드·권고·출처).
- 테스트 +6(inpatient 모듈 5 + 엔드포인트 1).

---

## [v1.20.10] 2026-07-06 — 심방세동 항응고 결정지원 (CHA₂DS₂-VASc + HAS-BLED)

> 확장 서베이(2026 논문/OSS)에서 식별한 **신규·무의존 차원**: 트윈이 안 다루던 고가치 조건의 공표 위험점수. 위험엔진을 ASCVD/CKD 밖으로 확장. 682 passed·ruff·tsc·vitest 32.

- **`risk/afib.py`**(신규): **CHA₂DS₂-VASc**(AF 뇌졸중 위험·가점 CHF/HTN/Age/DM/Stroke×2/Vascular/여성·연간위험 Friberg 2012 표·ESC 2020 권고 임계) + **HAS-BLED**(출혈 위험·≥3 고위험). 계수·해석 권위 출처 전사(Lip 2010·Friberg 2012·Pisters 2010·ESC 2020)·**worked example 검증**(75F·HTN·DM→5점·7.2%)·성별불명 fail-safe(None).
- **`/patients/{id}/afib-risk`**(신규 엔드포인트): 문제목록에서 조건 자동감지(단어경계 매칭·'essenTIAl' 오탐 방지)+query 오버라이드, HAS-BLED 구조화 자동(고령·SBP>160·eGFR<30)+오버라이드. 온디맨드·미저장·감사.
- **웹**: 위험평가 탭에 `AfibRiskCard`(CHA₂DS₂-VASc·HAS-BLED 밴드·연간 뇌졸중%·권고·출처).
- 테스트 +9(afib 모듈 worked example 6 + 엔드포인트 자동감지/오버라이드 2 + ...).

---

## [v1.20.9] 2026-07-06 — LR1 이온 모델 → 임상 신호 연결 (전기생리 안정성)

> v1.20.8 이온 모델이 창발시키는 **부정맥 취약 신호**를 환자 HR로 캘리브해 임상 지표로 노출. TT06(인간 모델)은 검증소스 취득 마찰로 보류, 대신 이미 확보한 LR1을 임상 가치로 레버리지. 675 passed·ruff·tsc·vitest 32.

- **`cardiac_lr1.ep_stability(hr)`**(신규): 환자 HR로 LR1 캘리브 → 견고한 창발 신호(율의존 캡처손실/전도차단·확장기간격 DI·정상상태 교대맥) → **안정성 밴드**(stable/caution/high). 단일 sim(~500ms)·초기 과도상태 교대맥 오탐 방지(정상상태 2박동 비교). *수치 불안정한 restitution 기울기는 band 미사용(S1-S2 프로토콜 필요).*
- **`simulate_ap`**: 박동별 APD90(`apd90_beats`) 추가(교대맥 분석).
- **`/organ/ward`**(환자 차트): cardiac_ap에 EP 안정성(band·apd90·DI·alternans·note) 포함. **`/organ/icu`**(코호트): 경량 파라미터(dt=0.06·beats=4·~150ms)로 밴드 산출 — **v1.20.8이 유발한 코호트 루프 성능 회귀 수정**(환자당 full sim → 경량).
- **웹 VitalsTab**: 밴드 색상 카드(안정/주의/취약·교대맥·capture·APD90·DI·근거·면책) 노출.
- 테스트 +3(`ep_stability`: 정상 안정·빈맥 취약·DI 단조).

---

## [v1.20.8] 2026-07-06 — 심장 0D 이온 모델 고도화 (Luo-Rudy 1991)

> `sim/organ.py`의 toy FitzHugh-Nagumo(위상학적) 심장 활동전위를 **검증된 이온 전류 모델**로 격상. 672 passed·ruff clean·**런타임 신규 의존 0**.

- **`sim/cardiac_lr1.py`**(신규): Luo-Rudy 1991 8상태 이온 모델(V·INa·ICa·IK) numpy 이식. 방정식은 오프라인 **Myokit** 큐레이트 `lr-1991.mmt`에서 전사(검증 소스). 적분=게이트 Rush-Larsen(강성 안정)·V/Ca forward-Euler.
- **검증**: 1Hz 페이싱 V_rest −84.4mV·V_peak +48mV·APD90 379ms·dVdt 376mV/ms(LR1 문헌 정합)·정지전위 Myokit 익스포트와 정확 일치. **APD restitution·율의존 캡처손실(교대맥/차단) 창발**(하드코딩 ERP 아님).
- **`organ.py::cardiac_action_potential`**: LR1 위임으로 교체 — 출력 계약 보존(capture_ratio·spikes·erp_s·waveform·params) + 생리 필드(apd90_ms·v_rest/peak_mv·dvdt_max·model_ref). 파형=피크 보존 다운샘플(upstroke 유지).
- **웹**: `/organ` 데모에 APD90·정점·정지전위·dV/dt·모델 표기 노출.
- **아키텍처**: Myokit 네이티브 Simulation은 Sundials 컴파일 필요→런타임 부적합 실증. **오프라인 검증 소스 → numpy 이식**(경량 자립·requirements 미추가). 문서 `docs/01-plan/myokit-lr1-cardiac-0d-2026-07.md`.
- 테스트 +4(`test_cardiac_lr1.py`)·`test_organ.py` 갱신(이온 지표·restitution).

---

## [v1.20.7] 2026-07-06 — FHIR writeback 검증 하드닝 (SaMD 안전)

> LLM/트윈 → 의료기록 쓰기(최고위험 표면)에 **POST 전 FHIR R4B 구조 검증**을 추가. 668 passed·ruff clean·prod py3.12 의존 해소 실증.

- **`writeback.py::_validate_fhir`**: RiskAssessment·DocumentReference를 R4B 모델로 `model_validate` — 누락 필수필드·타입 오류 시 `WritebackError`로 **POST 차단(fail-closed)**. 3개 write 함수(risk·sbar·soap) POST 직전 배선. 코드값 value-set 바인딩은 비강제(구조·필수 중심). 검증기 미탑재(ImportError)는 soft-skip(임상 write 미차단).
- **의존성**: `fhir.resources 8.3.0`(+fhir_core 1.1.9) — pydantic v2 기반(`<3.0,>=2.7.4`, 핀 2.11.10 충족·mcp 1.28.1 공존·**prod py3.12 dry-run 해소 실증**).
- **규제 정합**: SOUP-20 등재(soup-requirements FR/PR/KA/MON)·SBOM CycloneDX 컴포넌트 추가(직접의존 18→19).
- **테스트 +3**: 빌더 산출물 검증 통과·malformed 거부·fail-closed 배선(POST 미도달) 확인.

---

## [v1.20.6] 2026-07-06 — 사용 매뉴얼 + 정보 노출 강화

> 임상의가 화면 구성·위험 모델·출처를 스스로 이해하도록 **인앱 사용 매뉴얼**을 신설하고 접근 동선을 마련. 웹 32 vitest·tsc clean·next build ok.

- **사용 매뉴얼 페이지 `/manual`**(`app/manual/`): 안전 원칙·데이터 정책, 대시보드 읽는 법, 환자 의무기록 12탭 안내, **심혈관 위험 모델 해설표**(K-CVD preferred·PREVENT·PCE 주의·SCORE2-AP·UKPDS·NEWS2·CKD-EPI + 검증수준 §7), 배지·검증수준 읽는 법, 외부 연동(FHIR·SMART·CDS·MCP), 권장 진료 흐름. 라이트 임상 테마 정합.
- **진입 링크**: 환자 의무기록 차트 헤더 **우측 상단**("🗂 의무기록 차트" 옆 "📖 매뉴얼") + 대시보드 유틸 링크("📖 사용 매뉴얼").
- 문서 갱신: OVERVIEW·README 반영.

---

## [v1.20.5] 2026-07-06 — SCORE2-AP 임상 UI 노출 (활성화 아크 완결)

> v1.20.4에서 API 활성화한 SCORE2-AP를 임상 UI까지 노출 — 활성화가 임상의에게 실제로 보이도록 완결. 웹 **32 vitest**·tsc clean.

- **RiskTab(위험평가 탭) 다모델 비교에 SCORE2-AP 추가**: `score2apCvd10yrPct` 비교행(라벨 "SCORE2-AP(범아시아)"). 비-preferred·산출값 있을 때만(당뇨/범위밖=null→기존 필터가 자동 제외). K-CVD preferred 강조 구조 불변.
- **UI 데모 showcase 카드 stale 정정**: `app/ui/page.tsx` "SCORE2-AP (비활성)"·`verified={false}` → "(범아시아·검증)"·tier derived.
- Vitest 회귀: SCORE2-AP 산출 시 노출 / null 시 미노출 2건 추가.

---

## [v1.20.4] 2026-07-06 — SCORE2 Asia-Pacific 활성화 (보류 게이트 개방)

> 다모델 위험 패널의 **보류 스캐폴드**(SCORE2-AP)를 라이브로 승격. 게이트 재검 결과 = 개방: 이전 보류 근거(여성 계수 검증출처 부재)가 무효화됨 — SCORE2-AP 전체가 오픈 machine-readable(CRAN RiskScorescvd)로 취득 가능. 백엔드 **665 passed**·ruff clean.

### SCORE2-AP 활성화
- **여성 β·S0(0.9776) 검증취득**: SCORE2 2021 유럽계수(양성 동일 — CRAN RiskScorescvd `16_SCORE2-Asia-Pacific_func.R`) + 한국 Low region rescaling scale1/scale2(SCORE2-AP 2025 supplement Table 5·양성별, Europe PMC supplementaryFiles로 취득).
- **worked example 정확 재현**: 50M·Low·흡연·비당뇨·SBP140·TC5.5·HDL1.3 → **10.3%**(AP 논문/R패키지 예제 일치) — 전사 정확성 게이트, 회귀테스트로 고정.
- **남성 `cage_chdl` 부호 오류 정정**: −0.0426 → +0.0426(미활성이라 잠복했던 스캐폴드 오타, R 소스 정합).
- **비당뇨 스크리닝 대상**: `diabetes=True`→None(모델 의도 — 당뇨는 SCORE2-Diabetes 별도). risk-projection 교차검증 차원(K-CVD preferred 유지). **FHIR writeback 미참조 확인**(의료기록 쓰기 미영향).

### 거버넌스 §7 정합 (model_registry)
- **K-CVD stale 항목 정정**: 라이브·preferred·FHIR 기록 모델이 레지스트리에 `게이트/비활성`으로 표기되던 추적성 결함 수정 → `implementation/clinical=True`(worked example 재현). `_model_summary`에 K-CVD 포함(누락 갭 해소).
- SCORE2-AP를 §7 검증 레지스트리에 등재(산출 시 요약 포함).

---

## [v1.20.3] 2026-07-04 — MCP 소비 완결 (활성화·연동 가이드·검증·커버리지)

> MCP 아크 마감 — writeback 프로덕션 활성화 + 실 클라이언트 프로토콜 검증 + 연동 문서/예제 + 신규 모듈 100% 커버리지. 백엔드 **663 passed**·전체 커버리지 **88%**.

### writeback 프로덕션 활성화 (governance 사인오프)
- prod `MCP_WRITEBACK_ENABLED=true` → MCP 표면 15도구(읽기 12 + 쓰기 3). **활성 상태 안전 라이브 검증**: `confirm=false`→프리뷰만·미기록, `confirm=true`라도 SMART 세션 없으면 403 → **LLM 단독 쓰기 불가**(확인 + 실 임상의 SMART 세션 필수).

### 연동 검증·문서
- **실 MCP 클라이언트로 프로덕션 프로토콜 적합성 검증**: initialize 핸드셰이크(server=twin-mcp)→tools/list 15→`twin_cohort_kpi` 실데이터(curl JSON-RPC 아닌 정식 MCP).
- `docs/mcp-integration.md`(연동 가이드: 엔드포인트·다층 인증·15도구 카탈로그·클라이언트 등록·writeback 안전)·`services/twin/examples/mcp_client_demo.py`(참조 클라이언트).

### 커버리지 하드닝
- `twin/mcp_server.py`(신규 보안 민감 모듈) 70→**100%**(각 도구 성공 위임+via=mcp·writeback confirm/preview 분기·+14 tests). 전체 87→88%.

---

## [v1.20.2] 2026-07-04 — MCP v3 writeback 도구 (안전 기본값·flag off)

> MCP 서버에 **HIS FHIR 쓰기(writeback) 도구 3종** 추가 — 능력 출하하되 **기본 비활성**(프로덕션 읽기 전용 유지). 최고위험 표면(LLM→의료기록 쓰기)이라 **4중 게이트** + 인간 확인 루프. 백엔드 **649 passed**(+6)·ruff.

### writeback 도구 (mcp_writeback_enabled on일 때만 등록)
- `twin_writeback_risk` — 트윈 검증 위험 → FHIR RiskAssessment
- `twin_writeback_sbar` — SBAR 인계 → FHIR DocumentReference
- `twin_writeback_soap` — 경과기록 SOAP → FHIR DocumentReference

### 4중 안전 게이트
1. **`mcp_writeback_enabled` 플래그**(기본 off) → 도구 미등록. 켜기 전엔 MCP 표면 12종 읽기 전용 유지(`test_writeback_tools_absent_when_flag_off`).
2. **`confirm=false`(기본) = 프리뷰만·미기록** → 실제 write 함수 미호출. `confirm=true`라야 기록(인간 확인 루프·`test_writeback_preview_without_confirm_does_not_write`).
3. **admin 게이트**(`_require_admin`).
4. **per-user SMART 세션 필수**(`user_token` — 활성 세션 없으면 403·환자 스코프 IDOR 차단). + 동의 게이트·AI-flag·전건 감사(기존 writeback 인프라 내재).
- SOAP 자유텍스트에 `_PHI_ID_RE` 가드. **프로덕션 배포는 flag off** — 활성화는 governance 사인오프 후.

---

## [v1.20.1] 2026-07-04 — MCP v2 읽기 도구 확장 (6→12)

> v1.20.0 MCP 서버(프로덕션 활성화)에 **읽기 도구 6종 추가** — 임상 LLM 에이전트의 질의 범위 확대. 전부 읽기 전용·PHI admin 게이트·전건 감사(v1 패턴 동일). writeback(쓰기)은 별도 게이트로 분리 유지. 백엔드 **643 passed**(+8)·ruff.

### 추가 도구 (읽기 전용)
- `twin_handoff` — SBAR 인계 요약(트윈+FHIR 결정론적·AI 비의존)
- `twin_clinical` — HIS FHIR 온디맨드 임상 요약(진단·약물·알레르기)
- `twin_labs` — 검사 시계열(분석물질별·eGFR 파생)
- `twin_drug_check` — 약물 상호작용 + DUR 정본 점검(식약처 7유형)
- `twin_narrative_ask` — 비식별 컨텍스트 대화형 질의(트윈 AI·질문 PHI 가드)
- `twin_worklist` — (활성 고위험 알림 × 위험) 정렬 트리아지

### 안전
- 신규 6종 전부 기존 서비스 함수 직접 위임(HTTP 재진입 0·`{data,meta}` via=mcp)·`_require_admin`·감사(`endpoint=mcp:<tool>`)·`narrative_ask`는 질문에 `_PHI_ID_RE` 가드. **읽기 전용 불변식 유지**(writeback 0·테스트 강제).

---

## [v1.20.0] 2026-07-04 — MCP-FHIR 질의 서버 (읽기 도구 인터페이스)

> **Model Context Protocol 질의 서버** 신설 — 트윈 기존 읽기 표면을 표준 MCP 도구로 노출해 외부 임상 LLM 에이전트가 트윈/HIS를 대화형 질의. 새 지능 아님, in-process 어댑터. **flag off 기본(무회귀)**. 백엔드 **634 passed**(+15)·ruff·실앱 E2E 스모크.

### MCP-FHIR 서버 (SOUP-19)
- **`/mcp` 마운트**(`mcp==1.28.1` FastMCP streamable-HTTP·stateless·JSON-RPC) — `mcp_enabled` on일 때만 마운트, lifespan에 `session_manager.run()` 결합. off 기본 → 앱 표면·성능 무변화(`test_default_app_does_not_mount_mcp`).
- **읽기 전용 도구 6종**(각 기존 서비스 함수 직접 호출·HTTP 재진입 0·`{data,meta}` via=mcp): `twin_risk_projection`·`twin_early_warning`(NEWS2)·`twin_patient_overview`·`twin_cohort_kpi`(비PHI)·`fhir_read`·`fhir_search`.
- **신뢰경계(다층 fail-closed)**: 전송 api-key(`twin_api_key` 재사용·미설정 503·무효 401) → PHI 도구 admin(`X-Twin-Role`) → 자유텍스트 PHI 가드(`_PHI_ID_RE`) → 읽기 전용 불변식(writeback/부작용 도구 0·테스트 강제) → PHI 트윈 미저장 → DNS 리바인딩 보호(`mcp_allowed_hosts`).
- **감사**: 도구 호출 **전건** `PHI_ACCESS ... endpoint=mcp:<tool>` 형식 → 기존 `DBAuditHandler`가 `audit_logs` 영속(actor·resource·endpoint·ip). PHI 도구=`resource=Patient/<id>`, 코호트=`resource=Cohort(non-PHI-aggregate)`. prod 실증(admin 호출→DB 적재 확인).
- **규제**: SOUP-19(`mcp`, MIT) FR/PR/KA/MON 명세·전이 의존 목록. **CVE 스캔**: 신규 전이 의존(cryptography·pyjwt·sse-starlette 등) pip-audit 클린.
- **의존성**: `pydantic 2.10.4→2.11.10` 범프(mcp 1.28.1이 py3.12서 pydantic≥2.11 요구). prod 동등(py3.12·핀) 전체 스위트 무회귀 실증(신규 실패 0)·fastapi 0.137.1·pydantic-settings 2.7.1 호환.

### 검증
- `tests/test_mcp_server.py` 15개 — 인증/admin/PHI가드/위임·via표식/코호트/무회귀. **634 passed**·ruff clean. 실앱 E2E: `MCP_ENABLED=true` → `/mcp` 6도구·무키 401·liveness 무영향.

### 잔여 게이트(채택)
- 프로덕션 배포 검증 · 신뢰경계 리뷰 사인오프 · SBOM 전이 의존 반영(SOUP-19 KA 명시). v2 후속: `/assist`·`/handoff`·writeback 도구.

---

## [v1.19.0] 2026-06-27 — Pulse 생리엔진 + HIS 4건 결선

> **Pulse Physiology Engine 통합**(POC S0~S3 조건부 채택→feature) + **HIS 데이터 게이트 4건 결선**(PR#88 소비) + 웹 UX 노출. 백엔드 **619 passed**(+web Vitest 30)·CI 그린·prod 라이브.

### Pulse 생리엔진 — 비동기 예후 What-if (SOUP-18)
- **POC S0~S3·조건부 채택**: 공식 `kitware/pulse:4.3.1` 이미지 래핑 마이크로서비스(`services/pulse-poc/`, 127.0.0.1:8300·`pulse` 프로파일·twin-net). 결정성(바이트 동일)·문헌 검증·VM E2E.
- **`POST/GET /api/v1/kpi/pulse-forecast`**(관리자·비동기 잡): 시나리오(출혈/수액소생/폐렴) → `PulseClient`→`news2_score` 궤적 = **NEWS2 반응형→예측형 조기경보**(prod E2E: 출혈 sev0.8 → NEWS2 0→5 ~10분 선행). flag `pulse_enabled` 기본 off(503).
- **웹**: 운영콘솔 `/ops` Pulse 예후 패널(NEWS2 예측 곡선 SVG).
- **규제·보안**: SOUP-18·FMEA F16~19·SBOM 외부컨테이너. **trivy 이미지 스캔**(CRITICAL 36→13 apt 하드닝)·CI `pulse-image-scan` 잡(fixable CRIT 게이트).

### HIS 데이터 게이트 결선 (PR#88 소비)
- **#7 흡연**: `twin_vitals.smokingStatus`(CURRENT/FORMER/NEVER) → CVD 위험엔진(PCE·PREVENT·K-CVD) 결선. `smokerAssumed` 정직 표기·RiskTab 정확화(실측 흡연자🚬/비흡연 구분).
- **#5 기기 사용**: equipment `usageSummary` → PdM 사용강도 가중(`pdm.score`)·device 실가동 노출·메인 대시보드 표시.
- **#8 ACR/KDIGO**: 요크레아티닌/직접ACR → 정밀 ACR(mg/g)·KDIGO 알부민뇨·**KDIGO CKD 위험범주**(eGFR×ACR)·RiskTab 배지. ⚠️PREVENT full-model UACR 위험은 계수 게이트(미전사).
- **#2 CT 정합**: `OrthancClient.volume_sanity` — studyUID↔Orthanc 콘텐츠 정합(CT/MR 볼륨·슬라이스) 조기 검출, P2026-0008류(US 1장) 명확 실패. 라이브 검증(유효 CT133 통과·US/단일슬라이스 거부).

### 커버리지·기타
- `sim/calibration.py` 51→**100%**. 백엔드 619 passed·웹 Vitest 30.

---

## [v1.18.1] 2026-06-22 — 성능 트랙 (부하테스트 기반 병목 해소)

> 정적 분석 → 무위험 최적화 → **부하테스트(프로덕션 내부 API·동시성 스윕)로 정량 검증**. 부하테스트가 단일요청 분석으로 안 보이던 **두 실병목(`/kpi/cohort`·`/metrics`)을 드러내** 동일 캐시 패턴으로 100배+ throughput 개선. 백엔드 **574 passed**·CI 그린·다회 배포·재측정 검증. 백엔드 API 불변.

### 프론트 (C1)
- **차트 Three.js 동적 로드**(`next/dynamic`) — TwinVizTab(→PatientAvatar→three)을 트윈 탭 진입 시에만 로드. **차트 First Load 284kB→130kB(−54%)**.

### 백엔드 — SQL·집계 최적화
- **A1**: `patient_overview` 전 환자 트윈 풀로드+파이썬 필터 → PK 조회(`patient-{id}`) **O(N)→O(1)**.
- **A3**: DB 풀 튜닝(pool_size 10·max_overflow 20·recycle 1800·postgresql 한정). SSE는 스냅샷당 커넥션 open/close 확인(점유 없음).
- **B2**: 전역 알림 집계(`compute_alerts_cached` 3s) — 읽기 소비자만, reconcile 부수효과는 fresh. **부하테스트 적중률 79%**.
- **`/kpi/cohort` 30s 캐시**: 환자별 trajectory(TwinState 이력) 매요청 계산 병목 → **p99 −99.5%·throughput 4→927 req/s(115배)**·동시성50 타임아웃 61→0.
- **`/metrics` 출력 전체 5s 캐시**: 비용은 audit_anomaly.detect()+다수 COUNT(compute_summary 아님) → **p99 −98.5%·throughput 8→1018 req/s(127배)**·타임아웃 25→0.

### 측정·정직성
- **B1(차트 초기 로드 통합) 시도 후 되돌림**: chart-init 단일호출(직렬 223ms)이 기존 3-병렬호출(별도 커넥션·wall-clock 95ms)보다 느림을 실측 확인 → 되돌림. ThreadPoolExecutor 병렬화도 단일 httpx.Client 풀 공유로 무효. **측정이 가설을 반증**.
- 부하테스트는 **HIS 무관 DB-바운드 엔드포인트만**(프로덕션 HIS 과부하·서킷트립 방지), localhost·요청 한정.

---

## [v1.18.0] 2026-06-22 — 의무기록형(POMR) UX 전면 개편 + 프론트 테스트 하니스

> 디지털 트윈 웹을 **의무기록(Problem-Oriented Medical Record) 골격**으로 전면 재구성. 라이트 임상 테마·디자인 시스템(출처 시각언어)·환자 차트 12탭·시계열 플로우시트·임상 설명자료 신설 + 프론트 테스트 하니스(Vitest)·CI 통합·SCORE2-AP 검증자료 전사. **백엔드 570 passed · 프론트 22 passed**. 프로덕션 라이브·다회 배포. 백엔드 API 불변(프론트 재구성·스트랭글러 컷오버).

### 디자인 시스템 & 라이트 임상 테마 (`twin-web`)
- **디자인 토큰 + `.tw-light`**(흰 카드·연회색·AA 대비) + **출처 시각언어**(◆원자료/★WeRU.B 생성/◇파생/▽비검증/▢가정). `components/ui` 11종(Card·StatusChip·RiskGauge·TabBar·EmptyState 6상태·ReferenceTable 등). 전 화면 라이트(차트·`/ops`·대시보드·보조 8종, 3D 캔버스만 다크). "AI" → **WeRU.B** 전역 통일.

### 의무기록 환자 차트 12탭 (`/patient/[id]/chart`)
- 표지(sticky)+12탭(요약·문제목록·활력·검사·위험·투약·영상·경과·트윈·CDS·인계·감사). **스트랭글러 컷오버**(구 `/patient/[id]` → 리다이렉트).
- **시계열 플로우시트**: 활력(`/organ/ward` series)·검사(`/patients/{id}/labs` 신규·Observation 이력→분석물질별 일자 + eGFR 파생). 추세 스파크라인.
- **임상 설명자료**(공용 `ReferenceTable`): KDIGO·NEWS2(RCP)·ASCVD(ACC/AHA)·DUR·위험 기울기·HbA1c(ADA)·SBAR.
- **우측 인사이트 레일**(추천 액션→탭 딥링크)·**SOAP 에디터+write-back**(`/writeback/soap` 신규·SMART per-user·동의게이트)·**영상 썸네일**(`/imaging/preview`). 임상 서사 JSON 파싱 견고화.

### 운영 콘솔 (`/ops`) & 인프라
- 임상/운영 모드 분리·알림 우선 티어·KPI·코호트·위험보드→차트 딥링크.
- **프론트 테스트 하니스**(Vitest 3 + Testing Library·22 tests) + **CI 통합**(`web-test-build`에 `npm test`·node22). Dockerfile 멀티스테이지 standalone(확인).

### 위험엔진 — SCORE2-AP 검증자료 전사(fail-safe)
- 한국 Low 스케일(양성별)·남성 9개 표준계수·S0 0.9605 전사 기록. 여성 계수·S0는 검증출처 부재→날조 금지로 비움 → 엔진 None 유지(미검증 위험값 미노출). 활성 게이트 명문화. 흡연(HIS 미제공) 비흡연 가정 정직 노출.

---

## [v1.17.1] 2026-06-21 — W.Channel 서명 알림 발신 (HMAC X-HIS-Signature)

> 트윈 위험 알림을 W.Channel(슬랙 호환)로 발신, HIS 6종 웹훅과 동일 검증 규약. **429 passed**(+8)·프로덕션 라이브(테스트 발송 status 200·서명 openssl 교차검증 일치).

### W.Channel 서명 발신 (`twin/wchannel.py` 신규)
- 헤더 `X-HIS-Signature: sha256=HMAC_SHA256(secret, rawBody)` — HIS 6종 웹훅과 동일 규약. **직렬화 1회→raw 바이트 서명·전송**(`content=raw`, `json=` 재직렬화 금지)으로 검증부와 byte-for-byte 일치(UTF-8 멀티바이트 포함 openssl 교차검증).
- 비PHI 집계 카드(`severity:type` 건수만, 식별자 미노출 — 기존 `_notify` 규약 계승).
- 워커 신규 알림 자동발신(Apprise 규칙 경로와 독립) + **에스컬레이션도 W.Channel 발신**(미ACK 중대알림 일관성, alert별 1회 dedup).
- config `TWIN_WCHANNEL_{WEBHOOK,SECRET,LINK_BASE}`. SECRET 비우면 무서명 = W.Channel enforce 전 log-only 단계. CLI 테스트 발송 `python -m twin.wchannel`.
- **프로덕션 라이브**: 경로 A(공유 hook·secret), 테스트 1건 발송 status 200 확인. 남은 게이트=W.Channel측 enforce 플립(외부).

---

## [v1.17.0] 2026-06-21 — 운영 확장(집단·중재·예후·폐루프) + AI 멀티모달 결선 + 커버리지 하드닝

> v1.16.0 무의존 확장 로드맵(A군) 완주 + AI 서버 공동 결선 + 회귀 안전망 강화. **421 passed**(365→421, +56)·커버리지 70→77%·ruff·web build·프로덕션 배포 검증.

### 운영 트윈 확장 (로드맵 A — 무의존)
- **A3 집단(코호트) 트윈**: `GET /kpi/cohort` 병동 계층 위험분포·평균·악화 코호트·임상 부담 시점 집계(비PHI·bedRef→ward·trajectory 재사용)·대시보드 패널. prod 실데이터(8명·2병동) 검증.
- **A4 치료 중재 What-if**: 금연·강압(목표130)·혈당(HbA1c7.0)·스타틴(총콜−25%) 시나리오 + **전 위험모델 델타**(ASCVD·PREVENT·K-CVD·UKPDS·SCORE2-AP). `/risk-projection` treatments·웹 패널.
- **A5 예후 백테스트 하니스**: `prognostic.backtest()` 판정(보정/판별 밴드)·검정력 + 관리자 `POST /kpi/prognostic-backtest`(실 결과데이터 투입 즉시 실행).
- **A6 규제 심화**: IEC 62366 사용적합성(위해 사용시나리오 US1~10 + UI 위험통제 매핑)·임상평가계획(CEP, IMDRF 3축). 규제준비 산출물 7종.
- **A7 운영 폐루프**: 드리프트(model_drift) 알림을 reconcile/active_alerts/dedup/escalation 통합 파이프라인 결선(side-dispatch 해소). NEWS2 병동(`/organ/ward`) 자체 산출 + HIS EWS 교차검증.
- **A8 SCORE2-Diabetes**: 취득·검증 가능(Europe PMC xlsx+worked example)하나 region 유럽뿐 → 한국 재보정 게이트(보류).

### AI 서버 공동 결선
- **MedGemma 1.5 멀티모달 라이브**: 트윈 도입 요청서 발행 → AI 서버 `dcarrascosa/medgemma-1.5-4b-it:Q8_0`(멀티모달·한글 네이티브) 도입 확인. 트윈 인터페이스 무변경 자동 수혜.
- **심장 CT E2E 검증**: 데모 흉부CT(243062)로 roi=heart 실 메시(20K faces)+cardiac-ep(_LAT 60K·12-lead ECG) 프로덕션 종단 — P2026-0008 수정 없이 P2/R3 데모 결선.
- AI 게이트 추적·요청·회신 처리 문서화. 기술 기반 소개(`00-TECH-FOUNDATIONS`)·확장 로드맵.

### 회귀 안전망 (테스트 커버리지 하드닝)
- 외부 통합 경로 mock 단위 테스트: clients/ai 24→78%·orthanc 15→85%·his 59→74%·worker 36→59%·ingest(his/ops/patient/equipment) 20~52→78~93%. 전체 70→77%(+56 tests).

**위험 다모델 5종·운영 조기경보(NEWS2)·집단 트윈·치료 중재·예후 하니스·드리프트 폐루프. 무의존 확장 A군 소진 — 잔여 전부 외부게이트(HIS #2/#7·실데이터·예산).**

---

## [v1.16.0] 2026-06-21 — 신규 서베이 기반 강화: NEWS2 조기경보 + SCORE2-AP + 규제/AI 제안

> 신규 모델·논문·OSS 서베이([reference-survey-2026-06-21](../01-plan/reference-survey-2026-06-21.md))에서 발굴한 4개 강화. 344 passed·ruff·web build 통과.

### NEWS2 임상 악화 조기경보 (운영 트윈 신규 차원)
- `risk/news2.py`: RCP 2017 **결정적 표준 점수**(호흡·SpO2·산소·SBP·맥박·체온·의식 7 파라미터·밴드·red flag). 학습 아님·공개 표.
- `GET /patients/{id}/early-warning`: twin_vitals 산출(동의게이트·온디맨드·미저장·감사). 의식/산소 부재 시 가정 플래그.
- 웹 NEWS2 카드(밴드 색·단일 3점·부분 누락 표기). test_news2 11건.

### SCORE2 Asia-Pacific (한국 NHIS 재보정·다모델 패널 확장)
- `risk/clinical_score2ap.py`: SCORE2 **공개 알고리즘 구조**(변환변수·연령교호·LP·2단계 region 보정) + **fail-safe 게이트**(계수·한국 스케일 placeholder·`_COEF_VERIFIED=False`).
- `project()` `score2apCvd10yrPct`/`score2apAvailable` 병기·웹 표시·연령(40–69)·성별 가드. test_score2ap 7건.
- P1 게이트=SCORE2 2021 계수·2025 AP supplement 한국 스케일·worked example 전사(K-CVD 패턴, 계수 날조 금지). [plan](../01-plan/features/score2ap-localization.plan.md).

### 규제 — PCCP 초안 (규제준비 트랙 연장)
- `docs/05-regulatory/pccp-draft.md`: FDA PCCP(2025-08)/TPLC(2025-01) 기준 — 계수 갱신·드리프트 재보정 **사전 변경통제**(C1~C4)·변경 프로토콜·모니터링. 드리프트 모니터 연계.

### AI 서버 업그레이드 제안 (인터페이스 무변경)
- `docs/01-plan/ai-server-upgrade-proposal-2026-06.md`: MedGemma 1.5(2026-01)·TotalSegmentator 심혈관 업데이트(R3 심장 실 메시)·EP 대리모델(BLNM/LNODE) — 트윈 소비 무변경.

**테스트 327→344(+17: NEWS2 11·SCORE2-AP 7). 위험 다모델 패널 5종(PCE·PREVENT·K-CVD·SCORE2-AP·UKPDS) + 운영 조기경보(NEWS2).**

---

## [v1.15.1] 2026-06-21 — 전체 소스 검토 보완 (임상안전·보안 하드닝)

> 4-에이전트 전수 검토(백엔드·임상안전·웹·테스트갭)에서 식별된 결함 보완. 327 passed·ruff·web build 통과·프로덕션 배포 검증.

### 임상안전 (위험엔진)
- **K-CVD 자체 연령 외삽 거부**(40~79 자체 가드 — PCE 게이트 우연 의존 제거)·**생리범위 SBP sanity**(60~250).
- **성별 불명(U/null) 침묵 남성 폴백 차단** → None (PCE·PREVENT·K-CVD·UKPDS 공용 `sex_util`). 오분류 위험 제거.
- **K-CVD 입력 가정 노출**(`kcvdInputsAssumed` — TG·요단백 결측 중립대체 표면화)·**예후 자체검증 진행중 caveat**(`preferredModelNote`·disclaimer).
- **UKPDS 연령 상한·hba1c/sbp 정의역 보호**.

### 보안
- patients.py 5곳 하류 예외 누출(`str(e)`) → `ext_error`(PHI 경로 일관).
- knowledge 개인 스코프 `X-Twin-User` 필수(공유 'org' 폴백 차단)·삭제 신원 필수.
- audit_anomaly actor uid 알림 DB/스트림 **해시 마스킹**(원본은 관리자 전용).
- worklist `caredBy` 정확 매칭(부분문자열 오매칭 제거).

### write-back / 웹
- RiskAssessment에 **K-CVD·PREVENT 예측 포함**(검증모델 EHR 누락 회귀 가드).
- 웹 preferred 모델만 "권장" 배지·K-CVD 강조·가정입력 표시·`lv()` 위험레벨 누락→**회색 fail-safe**·세션 TTL 문구 정정.

**테스트 313→327(+14: 안전가드·_factors 추출·sex=U·상호작용 방향·writeback 다모델·요단백 경계·knowledge 401).**

---

## [v1.15.0] 2026-06-21 — 마일스톤: 규제준비 문서 트랙 + K-CVD 한국 위험엔진 라이브

> v1.14.0 무의존 소진 상태에서 갭 재검증("무의존 완전 소진" 과장 적발)으로 시작 → 두 무의존 트랙 완주: **(1) 규제준비 문서**(IEC 62304/ISO 14971 무의존 산출물) **(2) K-CVD 한국 ASCVD 위험엔진**(2일 게이트 돌파·라이브). 313 passed·ruff 클린.

### 규제준비 문서 트랙 (무의존, `docs/05-regulatory/`)
- **SBOM**(CycloneDX 1.5): 직접의존 17개·PURL·라이선스·protobuf CVE `not_affected` 분석(JSON 검증, 전이의존 미포함=빌드환경 게이트 정직표기).
- **SOUP 기능/성능 요구명세**: 17개 각 FR/PR/이상/모니터(IEC 62304 §8.1.2).
- **V&V 프로토콜**: S1~S9 사전정의 합격기준 + 실 테스트파일 매핑(§5.5–5.7), 예후정확도만 데이터 게이트.
- **FMEA 워크시트**: 15 고장모드 S/O/D·RPN(최고16<조치임계27, 조치필요 0), 중 잔여위험 3건.
- PDCA 완료 보고서(매치 96%)·인증로드맵 §6 ✅. 날조금지 준수(test_pce.py 미존재 적발→test_clinical.py 정정).

### K-CVD 한국 ASCVD 위험엔진 라이브 (게이트 돌파)
- **2일 게이트 돌파**: ln(TC)/ln(HDL) "중심화 미상"+NCBI 안티봇 차단 → 저널(e-epih.org) Supplementary 3 .docx 직접취득(안티봇 우회)·worked example 확보. **핵심: ln 콜레스테롤은 미중심화가 정답**(예제가 raw ln 사용).
- **엔진 전사·검증**: `clinical_kcvd.py` 성별 β·S0·상호작용(SBP×HTN약, 여성 TC×지질약)·요단백 딥스틱서수. worked example **정확 재현**(남 2.51%/합4.13158·여 1.48%/합2.40164) → `_COEF_VERIFIED=True`.
- **결선**: `project()`/`_factors` TG·요단백·지질약 배선, preferred=K-CVD(한국). 웹 P0 UI 자동 활성. PCE 한국인 1.9배 과대예측 해소.
- test_kcvd 19건(참조벡터·단조성·상호작용·fail-safe·2차게이트). PREVENT와 동일 패턴(machine-readable→프로그램추출→worked example 자동검증).

**테스트 304→313 · 위험엔진 다모델 한국 현지화 완성(PCE·PREVENT·K-CVD·UKPDS) · 트윈 무의존 완전 소진 · 잔여 전부 외부게이트(예후 결과데이터·인증실행/Class등급·심장FOV CT·AI후속·GPU·HIS).**

---

## [v1.14.0] 2026-06-18 — 마일스톤: 심혈관 위험엔진 현대화 + 환자 아바타 R1+R2+R3 완성

> v1.13.0~.10 세션 롤업. 무의존 개발 소진 상태에서 시작해 두 축을 완주: **(1) 위험엔진 현대화**(검증된 다모델 패널) **(2) 환자 아바타 공동진화 완성**(R1 생리+R2 형상+R3 심장 전기생리, AI팀 게이트 개방 즉시 결선·E2E). 전 항목 라이브 배포·검증, CI green.

### 심혈관 위험엔진 현대화
- **AHA PREVENT(2023) 라이브·검증**: 오픈소스 계수 프로그램추출+참조 vignette 교차검증 → 다지표(ASCVD 10/30년·총CVD·심부전)·HbA1c add-on·실활력(SBP/BMI). 실코호트 **PCE 1.9배 과대예측 실증**. 다모델 패널(PCE·PREVENT·K-CVD·UKPDS)·검증수준 표기·인구적합 caution.
- **위험모델 거버넌스**: 선택정책·검증게이트·재보정·**드리프트 모니터**(PSI 워커잡 라이브)·검증3단계. 예후 검증 인프라(prognostic 메트릭·트랙A 조사).
- **규제 준비**: IEC 62304 추적성·**SOUP 인벤토리**·**SaMD 인증 로드맵**.

### 환자 아바타 공동진화 완성 (R1+R2+R3)
- **R3 심장 EP 결선·E2E**(AI cardiac-ep): 표면 LAT(glTF `_LAT`)+12-lead ECG. 렌더링 선구현(대기 중)→AI 회신 즉시 오케스트레이션 결선→**라이브 E2E**(done·ECG·60K faces). v1.1 정밀화(다중개시·이방성) 자동 수혜·engine provenance.
- **다장기 메시**: AI roi heart/kidney/liver → 웹 폐·신장·간 버튼(신장 좌우 E2E 검증).

### 보안·견고성
- 보안 CVE(starlette 7건·FastAPI 0.137)·CI pip-audit 게이트·회복탄력성(서킷브레이커 실패주입)·수치 견고성·영상 한글번역·Pydantic V2.

**테스트 172→304 · 릴리즈 v1.13.0~.10 배포·검증 · 잔여 전부 외부게이트(HANDOFF).**

---

## [v1.13.10] 2026-06-18 — R3 cardiac-ep v1.1 호환 + 엔진 provenance

> AI cardiac-ep v1.1 정밀화(다중 개시부·이방성 전도, eikonal-surrogate-v1.1) — **인터페이스·포맷 불변이라 트윈 무변경**. 라이브 E2E 회귀 검증(done·ECG·60K faces). + 거버넌스 provenance.

- **회귀 검증**: 트윈 R3 E2E가 v1.1 엔진으로 정상(포맷 불변 — 트윈 코드 무변경, AI측 엔진 품질만 향상). 트윈 `_LAT` 히트맵이 v1.1의 다중개시·섬유방향 신장 LAT를 자동 렌더.
- **엔진 provenance**(IEC 62304 형상관리): cardiac-ep 폴이 AI `engine` 버전·`sites`/`cv_long`/`cv_trans` meta 통과 — *어느 엔진이 임상 LAT/ECG 생성했는지 기록*. 웹 R3 섹션 "엔진 eikonal-surrogate-v1.1" 표기. lat min/max는 AI 미제공 시 None(웹이 `_LAT`서 클라이언트 계산).
- test +2(engine·sites 검증). 304 passed·next build OK.

---

## [v1.13.9] 2026-06-18 — 다장기 메시 UI 결선 (신장·간)

> AI가 organ-mesh roi에 heart/kidney/liver 추가(v1.13.8) → 웹에 신장·간 메시 버튼 결선. 백엔드는 roi 일반전달이라 무변경.

- 환자페이지 아바타: `genMesh(roi)` 일반화 + **폐·신장·간 3버튼**(기존 폐 단일 → 다장기). 활성 roi 추적·장기별 상태/이모지.
- 백엔드 무변경(organ-mesh roi 일반전달 이미 가용). next build OK.
- → 다장기 환자특이 3D 아바타가 UI까지 완성(폐 라이브·신장·간 가용).

---

## [v1.13.8] 2026-06-18 — R3 심장 EP 결선 (AI cardiac-ep) + 다장기 roi

> **AI팀이 cardiac-ep 인터페이스 확정·구현**(표면 eikonal 대리·정점정렬 보장·glTF `_LAT`+12-lead ECG) → 트윈 오케스트레이션(결정1) 즉시 결선. v1.13.7 렌더링이 실데이터에 연결.

- **백엔드 오케스트레이션**: `AIClient.cardiac_ep_submit/poll` + `POST /imaging/{study}/cardiac-ep`(스테이징→AI 제출, hr·conditions[lbbb/rbbb/lvh/rvh/lqts]) + `GET /imaging/cardiac-ep/{job}`(폴링→meshUrl 프록시·12-lead ECG·LAT min/max) + `GET .../mesh`(_LAT glTF 동일출처 프록시). organ-mesh 패턴 미러링 + 공유 `_gltf_proxy` 헬퍼 추출(SSRF 가드 공용).
- **다장기 roi**: AI가 organ-mesh `roi`에 heart/kidney/liver 추가 → 트윈 일반전달이라 코드변경 0(kidney/liver 메시 즉시 가용).
- **웹**: 환자페이지 "심장 EP(R3)" 버튼 → submit→폴링→실 12-lead ECG(EcgPanel)+심장 표면 `_LAT` 히트맵(아바타). 미생성 시 합성 미리보기 폴백.
- 테스트 +5(cardiac-ep submit·폴링 ready+ECG·pending·인증·conditions). 304 passed·organ-mesh 무회귀·next build OK.
- ⏳ 실심장 메시 E2E: 심장 FOV 포함 흉부 CT 스테이징 시 완성(현 데모 CT는 폐 FOV) — 오케스트레이션 검증 완료.

---

## [v1.13.7] 2026-06-18 — R3 심장 EP 렌더링 선구현 (포맷 확정분·합성)

> AI cardiac-ep 대기 중, **합의된 출력 포맷(결정2)만** 선구현. 오케스트레이션(결정1·AI 회신분)은 미구현(원칙 준수). AI 인터페이스 확정 시 합성→실데이터 즉시 활성.

- **`lib/cardiacViz.ts`**: LAT(활성화시각) 히트맵 컬러맵(파랑 early→빨강 late·클램프)·`applyLatHeatmap`(glTF `_LAT` 정점속성→vertex color)·합성 LAT/12-lead ECG 생성기(렌더 검증).
- **`components/EcgPanel.tsx`**: 12-lead ECG 패널(합의 포맷 `{leads, fs_hz, duration_ms}`·표준 4×3 배치 SVG).
- **`PatientAvatar`**: 로드된 메시에 `_LAT` 있으면 히트맵 자동 적용(없으면 위험색) — 렌더 capability.
- 환자페이지: "🫀 R3 심장 EP 미리보기 (합성·AI 미연결)" 접이식(명확 표기·임상오인 방지).
- next build OK·컬러맵 경계 검증. **AI 오케스트레이션 미연결** — 인터페이스 확정 시 결선.

---

## [v1.13.6] 2026-06-18 — 드리프트 모니터 워커 결선 (거버넌스 §5)

> 위험분포 드리프트 탐지 로직(PSI)을 워커 잡·엔드포인트로 결선. **비PHI**(TwinState 파생위험 집계, HIS 재페치·동의 불요). 299 passed.

- **워커 잡**(`_scheduled_drift`, 일 1회): TwinState(인제스트별 파생위험) 시간윈도우 분할(baseline vs recent)·PSI → 유의 드리프트 시 `model_drift` 알림(재보정 검토).
- **`risk/drift.py`**: PSI bins 표본 적응(작은 코호트 노이즈 방지).
- **`GET /kpi/drift`**(관리자): 현 드리프트 리포트(피처별 PSI·밴드).
- 비PHI 집계만(개별 환자값 미노출). config `drift_enabled`·`drift_interval_hours`. 테스트 +9(합성 검증·드리프트 플래그·엔드포인트 게이트).
- ⚠️ 현 코호트 정적·합성이라 실측은 "insufficient/stable" — 실 운영 데이터 흐름 시 활성(인프라 선배치).

---

## [v1.13.5] 2026-06-18 — 모델 검증 수준 표기 (거버넌스 §7)

> 멀티모델 시스템서 각 위험모델의 검증 단계(구현→타당도→예후)를 임상의에게 표기 — 신뢰수준 명시.

- **모델 레지스트리**(`risk/model_registry.py`): 모델별 검증 stages·level(검증/부분/게이트)·note. PREVENT/PCE/K-CVD/UKPDS/CKD-EPI.
- `project().modelValidation`: 산출된 모델의 검증 요약 — 예후는 결과 데이터 게이트라 "진행중" 표기, PCE는 한국인 주의·PREVENT 권장.
- 웹 환자페이지: "ⓘ 모델 검증 수준" 접이식(검증=초록·게이트=빨강). 거버넌스 [risk-model-governance §7](../02-design/risk-model-governance.md). 테스트 +5(290 passed).

---

## [v1.13.4] 2026-06-18 — 위험 표시 모델 귀속 명료화 (의료 안전)

> 다모델 패널에서 검증/비검증·모델 출처를 임상의가 구분하도록 웹 라벨 명료화(혼동 방지).

- **PCE 명시**: 상단 "ASCVD 10년" Row → "ASCVD 10년 (PCE·레거시)" — PREVENT(권장 카드)와 구분.
- **비공인 지수 표기**: "종합 위험지수" → "종합 위험지수 ⚠비공인·참고" — 검증 엔진(ASCVD/PREVENT)과 시각 구분.
- 백엔드 무변경(라벨만). 검토 후 스킵: PCE AA 계수(한국 무관·PREVENT 인종무관 대체)·nibabel skip(워커 전용).

---

## [v1.13.3] 2026-06-18 — 실 활력(SBP·BMI) 배선 — 전 위험엔진 정밀화

> 발견: A3 일반병동 활력(`twin_vitals`, 동의게이트)에 실 SBP·BMI·키·몸무게가 있으나 위험투영에
> 미배선이었음(SBP=120·BMI=30 가정 사용 중). 배선 → 전 엔진(PCE·PREVENT·K-CVD·UKPDS) 정밀화. 285 passed.

- **실 SBP 주입**: risk-projection이 `twin_vitals` 최신 측정의 systolicBp 사용(기존 SBP 미측정→120 가정 대체). 고혈압자 과소추정 해소.
- **실 BMI 주입**: PREVENT 심부전(HF) 모델이 실 BMI 사용(기존 30 가정 대체). `bmiMeasured` 플래그·웹 "BMI 미측정 가정" 동적 제거.
- **동의 게이트 준수**: 미동의/활력 부재 시 가정 폴백(무차단). `vitalsUsed` 표기.
- 라이브: BMI 33(비만) → HF 11.4%(가정 30=9.4% 대비 정밀화). 테스트 +2.
- 잔여 입력 갭: 흡연(HIS 미노출)·UACR(요크레아티닌)·SDI(우편번호) — 핸드오프/게이트.

---

## [v1.13.2] 2026-06-18 — PREVENT Enhanced: HbA1c add-on (당뇨 정밀화)

> PREVENT 보강 모델 도입 — 당뇨 환자 HbA1c로 위험 정밀화. coefs_prevent.xlsx hba1c_10/30
> 추출·PooledCohort 테스트 케이스 교차검증(50세 당뇨·hba1c 7.5 → ASCVD F 8.35%·M 9.37% 재현). 283 passed.

- **HbA1c add-on 모델**(`_PREVENT_HBA1C`): hba1c 항(`(hba1c−5.3)×당뇨여부`·미싱지표)·ascvd/cvd/hf × 10·30년. 트윈 HbA1c 보유 시 base 대신 자동 선택(코호트 전원 T2DM → 글리세믹 반영).
- `project()`: `preventModel`(PREVENT|PREVENT+HbA1c) 표기. 웹 카드에 "HbA1c 반영" 노출.
- 라이브: 혈당조절 불량(hba1c 8.5) → enhanced가 base보다 높은 위험(정밀화). 테스트 +2(add-on vignette·base 차이).
- ⚠️ UACR add-on은 보류: 트윈은 마이크로알부민(mg/L)만 보유, PREVENT UACR(mg/g)은 요크레아티닌 필요(부분 게이트).

---

## [v1.13.1] 2026-06-18 — PREVENT 심화: 30년 위험 · 심부전 · 총 CVD

> v1.13.0 PREVENT(10년 ASCVD)를 다차원 확장. coefs_prevent.xlsx의 base_30 계수 추가 추출·
> 참조 vignette 교차검증(30yr ASCVD 35.4%·총CVD 53%·HF 39% 정확 재현). 281 passed.

- **30년 위험**: `_PREVENT_COEF` 호라이즌 중첩(10·30년)·30년 모델 age² 항 포함. `preventAscvd30yrPct`(청년/중년 장기 위험 — PREVENT 차별점).
- **심부전(HF) 10년**: `preventHf10yrPct` — PREVENT만의 심부전 예측 차원(첫 도입). ⚠️ HF는 BMI 의존인데 트윈 BMI 부재→30 가정(웹 "BMI 미측정 가정" 표기, 입력 확보 시 정밀화).
- **총 CVD 10년**: `preventCvd10yrPct`(ASCVD+HF 등 종합).
- 웹 환자페이지: PREVENT 카드에 4지표(ASCVD 10/30년·총CVD·심부전) 병기.
- 테스트: 30년 vignette·30y>10y 단조성. `prevent_risk(outcome, horizon)` 10/30 지원.

---

## [v1.13.0] 2026-06-18 — 심혈관 위험엔진 현대화(AHA PREVENT 라이브) · 검증·보안·회복탄력성 강화

> 무의존 개발 소진 상태에서 외부 게이트 재점검 후, **위험엔진 현지화·예후 검증·시스템 강화** 트랙 완주.
> 핵심: **AHA PREVENT(2023) 라이브·검증** — PCE의 한국인/구식 한계를 현대 검증 모델로 교정. 280 passed, ruff·CI green.

### ★ 심혈관 위험엔진 현대화 — AHA PREVENT 라이브
- **AHA PREVENT(2023) 구현·검증·활성**: bcjaeger/PooledCohort 오픈소스(`coefs_prevent.xlsx`·`R/prevent.R`)서 계수·함수형태 **프로그램적 추출**(openpyxl, 손전사 아님) → **참조 vignette 교차검증 통과**(50F→ASCVD 9.2%·총CVD 14.7%·HF 8.1% 정확 재현) → 활성. 인종무관·CKM 통합(eGFR 동일식)·스플라인 매듭·logistic. `clinical_prevent.py`(ascvd/cvd/hf 10년 성별)·연령가드 30~79.
- **다모델 패널**: `project()`가 PCE·PREVENT·K-CVD·UKPDS56 병기. `preferredAscvdModel=PREVENT`(검증·현대), PCE에 인구적합성 caution(한국인 과대·여성 과소). 웹 환자페이지 PREVENT/caution 노출.
- **K-CVD 한국 현지화(게이트)**: `clinical_kcvd.py` 스캐폴드(계수 placeholder·`_COEF_VERIFIED` 2차 게이트·Cox·요단백 매핑). readable 소스 부재로 게이트 유지(사람 1스텝 시 활성). 입력 라이브 확인(TG·마이크로알부민).
- **PCE vs PREVENT 실코호트 실증**: 실 환자 7명 → 평균 **PCE/PREVENT=1.9×**(문헌 "PCE 2배 과대예측" 재현, 고령 2.4×). `docs/03-analysis/pce-vs-prevent-cohort`.

### 예후 검증 인프라
- **예후 메트릭 모듈**(`risk/prognostic.py`): calibration(in-large·slope IRLS·decile)·Harrell C(검열)·Brier. **합성 검증 11건**으로 데이터 무관 정확성 증명(완전보정→slope≈1·무작위→C≈0.5).
- **임상 위험엔진 검증**(`test_risk_validation` 18건): ACC/AHA 교과서 예제(55F=2.1%) 정확 재현·단조성·경계·라이브 코호트 타당성. 리포트 `docs/03-analysis/risk-engine-clinical-validation`.
- 예후 검증 기획 v2(적대적 검토)·트랙 A 외부코호트 조사(K-CVD 재구성)·IEC 62304 추적성 매트릭스.

### 보안·회복탄력성·품질
- **보안 CVE**: 프로덕션 pip-audit → **starlette 0.41.3 7개 CVE 해소**(FastAPI 0.115.6→**0.137.1**·starlette 1.3.1, 코드 호환·CI 검증). **CI `security` 잡**(pip-audit 게이트, 신규 CVE 차단).
- **회복탄력성**(`test_resilience` 8건): 서킷브레이커 상태머신·HIS 실패주입(open 시 HTTP 미발생 즉시차단·복구).
- **수치 견고성**(`test_numerical_robustness` 10건): forecast HW·backtest·스윕 퇴화입력 안전(NaN/크래시 방지).
- **영상 AI 한글 번역**(`/imaging/translate`): MedGemma 영어 판독→qwen2.5 한글화(온디맨드·PHI-ID 차단). 구조화/비교 판독 테스트 보강. Pydantic V2 현대화.

⚠️ **배포 주의**: FastAPI 0.115→0.137 의존성 상향 → 재빌드 필요. 자동검증(280 passed·CI green) 통과했으나 운영 스모크 권장.

---

## [v1.12.1] 2026-06-12 — 보안 하드닝 (code-analyzer 세션 신규 표면 재점검)

> 이번 세션 신규 표면(~1300줄) code-analyzer 재점검 → critical/high 3건 수정. 202 passed, ruff 통과.
> 비PHI 불변식 위반 0(빌더·게이트 예외·경로검증·에러일반화는 설계대로 양호).

- **C1(critical·SSRF)**: organ-mesh glTF 프록시가 AI 반환 `mesh_url`을 `https://`만 확인하고 페치 → 내부망(orthanc·redis·169.254 메타데이터) 프록시 악용 가능. **`_mesh_url_allowed` 가드**: 허용 호스트 allowlist(`mesh_url_allow_hosts` + AI base, 접미사 매칭) + 사설/루프백/링크로컬/예약 IP 차단. AI 인증헤더는 S3 미전송(기존 양호 유지). 단위테스트.
- **H1(high·SSE 레이스/누수)**: 아바타 스트림 동시성 카운터 체크-증가 사이 블로킹 HIS 호출 → 상한 우회·증가/감소 비대칭 누수. **`threading.Lock`으로 체크+증가 원자화** + 페이로드 빌드를 제너레이터 내부로 이동(증가·감소 1:1, 누수창 제거).
- **H2(high·자유질문 PHI)**: narrative/ask가 의료진 자유질문을 AI chat로 전송. **주민번호/MRN 추정 숫자열 서버측 차단**(`_PHI_ID_RE` → 400 PHI_SUSPECTED). 단위테스트.
- **L1**: `_cleanup_expired` 무성 except에 log.debug 추가.
- 수용/문서화(미수정): M2 대형 시리즈 메모리 피크(768m+lean으로 완화), M3 스트림 헤더 후 에러, M4 mtime 정리 위생, `X-Twin-*` 무서명 헤더(기존 trust-boundary, 신규 코드가 미확대).

---

## [v1.12.0] 2026-06-12 — 영상 AI 고도화(E5): 사전검증 + 이중판독 · forecast 테스트 결정화

> 아바타 트랙은 AI 게이트(R3 인터페이스·다장기 roi 0마스크)라, 검증된 AI 엔드포인트로 기존
> 영상 기능 고도화(plan E5). + 기존 시각의존 플래키 테스트 결정화. 200 passed, ruff 통과.

### 영상 AI 고도화 (E5)
- **`AIClient.vision_precheck/vision_dual_read`** — AI `/api/vision/medical/{precheck,dual-read}`.
- **`POST /imaging/precheck`**: 품질(노출·해상도·블러)+분류(모달리티·부위·의료영상 여부) 사전 게이트. is_medical은 classification 내부서 보정.
- **`POST /imaging/dual-read`**: MedGemma 1차+2차 독립 판독 + 비교(단일모델 누락 보완).
- 웹 영상 페이지: 사전검증 배너(분류·해상도·품질이슈) + 이중판독(1차/2차/일치도). 스터디 전환 시 초기화.
- 테스트 +4(precheck·무영상404·dual-read·인증). 라이브: 흉부 CR → precheck(chest/xray·BLURRY)·dual-read(폐렴 소견·비교).

### forecast 테스트 결정화 (기존 플래키 수정)
- `test_forecast_saturation_alert`가 **시각 의존 플래키**였음(시드가 추세 없는 사인이라 포화 첫 교차가 now의 시각에 따라 알림창 12h 밖으로 이탈 → 간헐 실패, CI 간헐 red). `_seed_ops_states`에 `trend` 파라미터 추가, 포화 테스트를 **상승 추세 시드**(주석 의도와 일치)로 결정화. 프로덕션 로직 무변경(테스트 시드만).

---

## [v1.11.0] 2026-06-12 — 아바타 C단계: 환자 특이 폐 메시(glTF) 결선 (R2 종단)

> AI 서버가 R2(영상→장기 메시) 엔드포인트를 공개 → 트윈이 **CT→AI 폐 메시(glTF)→아바타 렌더**
> 전 경로를 결선. R1(생리)+R2(형상)로 **환자 특이 3D 아바타 완성**. 196 passed, ruff 통과.

### 백엔드 오케스트레이션
- **`AIClient.organ_mesh_submit/poll`** — AI `/api/vision/medical/organ-mesh`(202+폴링).
- **`POST /imaging/{study}/organ-mesh`**: CT 스테이징(stage_ct) → AI 제출 → {jobId, pollUrl}. 인증·감사.
- **`GET /imaging/organ-mesh/{job}`**: 폴링 → {status, ready, meta(폐엽·faces·seconds)}. S3 presigned 미노출.
- **`GET /imaging/organ-mesh/{job}/mesh`**: glTF **동일출처 스트리밍 프록시**(브라우저 CORS 회피·presigned 은닉, AI 인증헤더 S3 미전송). 비식별 지오메트리만.

### 프론트 (glTF 렌더)
- **PatientAvatar `GLTFLoader`**: meshUrl 폐 메시 로드 → 절차적 폐 대체(bbox 정규화·fit 스케일·호흡 애니메이션·위험 색/알림 펄스·축 정렬 근사). 로드 실패 시 절차적 폴백.
- 환자 페이지: "폐 메시(C)" 버튼 → 제출·폴링·meshUrl 주입(환자 CT 없으면 데모 흉부 CT). 진행 상태 표시.

### 라이브 검증 (트윈 경유 종단)
- POST→폴링(segmenting→done 18.7s)→**glTF 프록시 HTTP 200·model/gltf-binary·15.2MB·폐 5엽·844,642 faces** ✓
- 테스트 +5(제출·인증·폴링 ready/pending·잘못된 job).

**아바타 공동진화 A·B·C·D 전 단계 라이브** — R3(심장 EP)만 선택 잔여.

---

## [v1.10.0] 2026-06-12 — 아바타 D단계: 내러티브 대화 패널 (공동진화 로드맵 완주)

> 아바타 공동진화 plan(A·B·C·D)의 마지막 트윈 무의존 단계 — Patient-360 비식별 요약을
> AI LLM 내러티브로 격상 + 대화형 후속질의. 191 passed, ruff 게이트 통과.

### D. 아바타 내러티브 (⚡트윈 무의존 — 기존 AI LLM 확장)
- **`GET /patients/{id}/narrative`**: Patient-360 비식별 요약(age·sex·진단명·약물명·위험점수·활성알림 — name/mrn 미전송) → AI `chat` 구조화 내러티브 `{status, cautions[], guidance[]}`. evidence=true 시 X7 공유 KB 근거. AI 미가용 시 요약만(폴백).
- **`POST /patients/{id}/narrative/ask`**: 비식별 컨텍스트 + 의료진 질문 → AI 대화 답변. 온디맨드·미저장·감사.
- 웹 환자 페이지: 아바타 옆 내러티브 카드(상태·주의·지도) + 후속질의 대화. PHI 미입력 안내.
- `_clinical_summary` 헬퍼(비식별 단일소스)·`_parse_narrative`(JSON 추출). 테스트 +3(구조화·비PHI·폴백·ask·400).

라이브: 실 환자 ASCVD 30.9% high → 상태/주의(심혈관위험)/지도(혈압·혈당 조절) 생성, ask 맥락 답변 확인.
**아바타 공동진화 트윈측 A·B·D 완주** (C=영상메시·EP만 AI GPU 대기).

---

## [v1.9.0] 2026-06-12 — AI 신규 의료 API 4종 통합 (생리 스트림·약물안전·규제)

> WeRU.B AI 서버 의료 API 대폭 확장(의료도메인 104 endpoint) 점검 후, 트윈 궤적에 직결되는
> 4종을 풀스택 통합. 트윈 사용 중 6개 엔드포인트 회귀 없음 확인. 188 passed, ruff 게이트 통과.

### ① physiology/stream → 아바타 실시간 틱 (A단계 라이브 격상)
- `AIClient.physiology_stream` + `GET /patients/{id}/avatar/stream`(SSE meta→frame→done→end).
  동기 series 스냅샷 → 서버 구동 NDJSON 라이브 틱(hr/rr/glucose/CO). 비식별·동시상한·감사·AI실패 폴백.
- 웹 PatientAvatar `streamUrl`+EventSource→박동/호흡 서버 구동·"● LIVE" readout.

### ② 식약처 DUR 정본 + ADR (약물안전 격상)
- `AIClient.dur_check`(7유형 정본 미러)·`predict_adverse_drug`. `GET /drug-check` 강화(상호작용+DUR+ADR 옵트인, best-effort).
- 웹: DUR 금기/노인주의/효능군중복 블록. ⚠️ DUR 매칭은 제네릭명에서 동작(약물명 정규화 AI 소유).

### ③ 의료법 RAG 규제 자문 (medical-law 도메인)
- `AIClient.medical_law_ask` + `POST /audit/legal`(관리자 전용). IEC 62304/SaMD·동의·기록·개인정보 적법성.
- 웹 감사 페이지: 규제 자문 질의 카드(답변·근거·인용).

### ④ R2 메시 엔드포인트 — AI측 부재 확인
- OpenAPI 감사 결과 영상→glTF 엔드포인트 미공개(vision은 2D 판독뿐). 트윈 페치 경로는 라이브 완비.
  문의 정리: `docs/01-plan/ai-server-avatar-r2-lungs-poc-ready.md §6`.

### 테스트
- +8 (avatar stream 2·drug-check 3·legal 3). 회귀 0.

---

## [v1.8.1] 2026-06-12 — R2 lungs PoC 페치 경로 종단 라이브 · 변환 메모리안전화

> 데모 흉부 CT "합성 크래시" 오진 정정 + AI 페치 도달성 해결. AI 액션(세그→glTF)만 잔여.

### 진단 정정 — 실 흉부 CT였음
- 데모 PACS 133슬라이스 CT(studyUID …243062)는 **정상 흉부 CT**(512²·voxel 0.703×0.703×2.5mm·HU −2048~3071·폐공기 54%/연부 21%/뼈 2.4% 실 해부 분포). 기존 "합성 CT가 dicom2nifti 크래시"는 **오진** — 진짜 원인은 **twin-api 512MB 컨테이너 OOM-kill**(dicom2nifti 전 슬라이스 동시 로드, cgroup OOM이 uvicorn 동반 살해 위험).

### 변환 메모리 안전화 (lean 경로)
- **`imaging_stage._lean_convert`**: dicom2nifti(전체 로드) 대체. 슬라이스별 디스크 스트리밍 → 프리얼로케이트 int16 볼륨 → LPS→RAS 어파인 + RescaleSlope/Intercept 보존(HU). `_VOXEL_BUDGET=45M` 초과 시 stride 서브샘플(메모리 상한 보장). 별도 spawn 프로세스·타임아웃 격리 유지, 부모 raw 바이트 조기 `clear()`.
- **docker-compose**: twin-api `mem_limit 512m→768m`(영상 변환 버스트 헤드룸, 호스트 9GB 여유). 라이브 변환 피크 **393/768MB·OOMKilled=false**.

### AI 페치 도달성 해결
- **`.env MESH_STAGE_PUBLIC_BASE=https://twin.example.org/api/twin`**: stage-mesh가 절대 서명 URL 발급.
- **twin-web `middleware.ts`**: `/api/twin/api/v1/imaging/staged/*`를 세션 게이트 예외(HMAC 토큰이 인증). 종단검증: 243062 stage→35.3MB NIfTI.gz→**공개 URL(Cloudflare) 세션 없이 HTTP200·application/gzip** 페치 성공. 게이트 회귀 없음(타 `/api/twin`=401).
- 전달문서 `docs/01-plan/ai-server-avatar-r2-lungs-poc-ready.md`. **AI 액션 잔여**: 서명URL 페치→TotalSegmentator→lungs glTF.

### 테스트
- `test_imaging_stage` +2(lean 변환 볼륨 기하/HU 보존·복셀버짓 서브샘플). 컨테이너 실 의존성 검증 PASS.

---

## [v1.8.0] 2026-06-11 — 아바타 AI 생리 연동(A단계) · R2 메시 스테이징

> AI 서버 공동 진화: R1 `werub-physio-v1` 라이브 연동 + R2 영상 스테이징 인프라. 테스트 178/178.

### 아바타 A단계 — AI 다계통 생리 연동 (0D→AI 격상)
- **`AIClient.physiology()` + `GET /avatar?physio=true`**: 비식별 컨텍스트(age·sex·conditions·meds·egfr·vitals)로 AI `POST /api/medical/physiology` 호출 → series 8채널(hr·map·sbp·dbp·rr·spo2·glucose_mgdl·cardiac_output_lmin)을 아바타 organs에 매핑(설계 §8 A-훅, 컴포넌트 무변경). **name/mrn AI 미전송**(테스트 단언). AI 미가용 시 0D 폴백.
- **커플링**: 트윈이 구조화 위험(egfr<60→ckd·당뇨)에서 토큰 도출(FHIR 표시명 매칭 회피). 라이브 검증 glucose 95→158(당뇨 반영). 약물 매칭은 **AI 소유**(트윈 원문 전송 — 한글/브랜드 OK, drug_norm 도입 후 AI 봉합으로 제거).
- 웹: 아바타 카드 "AI 생리" 토글 + 생리 패널(혈당·CO·커플링·약물반응).

### R2 영상 메시 스테이징 (AI lungs PoC 준비)
- **`imaging_stage.py`**: Orthanc CT 시리즈(`download_ct_series` WADO-RS) → dicom2nifti NIfTI.gz(**별도 프로세스+120s 타임아웃 격리** — 변환 크래시/행이 api 워커 안 죽임, 라이브 검증) → HMAC 서명 토큰(study해시+exp·TTL 10분·임시파일).
- **`POST /imaging/{study}/stage-mesh`**(인증·감사) → 서명URL · **`GET /imaging/staged/{token}`**(별도 라우터·API키 불요·HMAC 인증, AI 페치). 비식별(NIfTI=DICOM 태그 미포함).
- 라이브: 단일슬라이스 CR→422·무효토큰→404·미인증→401·데모 CT 크래시→격리(워커 생존). 실 흉부 CT 시 정상 변환.
- 의존성 `dicom2nifti`(pydicom·nibabel). 테스트 7건(avatar 2·stage 5) + offhours 시각의존 플래키 결정화.

### Notes
- AI 협의: R1 8키·체중 남70/여58·8채널 확정. R2 폴링·fast(3mm)·폐엽별 .glb 수용. R3 보류.
- 잔여: 실/공개 흉부 CT stage→AI lungs PoC · AI 페치 도달성(`MESH_STAGE_PUBLIC_BASE`).

---

## [v1.7.0] 2026-06-11 — 환자 아바타 B · A4 종단 · 코드 보강

> v1.6(확장 v2) 이후 아바타 공동진화 B단계·A4 write-back 종단·code-analyzer 보강. 테스트 171/171.

### 환자 아바타 공동 진화 — B단계 (Match 95%)
- **다장기 3D 아바타** + Patient-360 오버레이: `GET /patients/{id}/avatar`(base=overview 위험만 심장ASCVD·신장CKD·폐중립, `?vitals=true` 동의게이트 enrich, 오버레이=알림 type/severity/organ만[message/target 드롭], imagingCount). `components/PatientAvatar.tsx`(절차적 심장·폐·신장 Three.js, HR박동·RR호흡·위험색·알림펄스, **`meshUrl?` prop=AI R2 메시 훅**, 숫자 폴백). 환자 페이지 아바타 카드.
- **AI 서버 공동 진화 협의**: GPU 보류→AI 서버(RTX5080) 공동 연산. R1 생리 ODE(커플링 2개)·R2 영상→메시(fast 3mm·서명URL 비동기)·R3 EP(보류). 트윈=오케스트레이션·오버레이·렌더·거버넌스. 인터페이스(`organs`/`overlays`/`meshUrl`)가 A/C/D 격상 훅 — AI 산출 도착 시 무변경 교체.

### A4 write-back 실 201 종단 (HIS 회신 후)
- P2026-0001(성인 동의자) → **RiskAssessment 실 201**(`a2cf30d2…`, ASCVD 30.9% high·2예측) · **SBAR DocumentReference 실 201**(`5073c08b…`). 동의 active·AI-flag·`application/json`. 실 블로커=잘못된 MRN(오타)+Content-Type(트윈 이미 준수). **A4 전체 마감.**
- X7 팀공유 RAG 라이브 확정(AI `ns:team:{dept}` 필터 정상). #4 Bulk export 미지원→온디맨드. #5 EquipmentUsageLog는 API 미노출 실측→HIS 노출 요청(X8 격상 보류·정직).

### 코드 보강 (code-analyzer — 비PHI 불변식 무영향 확인)
- **H1** 시뮬 horizon/arrival 상한(워커 행 차단) · **H2** OR-Tools 모델크기 상한(OOM 차단) · **H3** 시나리오 삭제 소유자/관리자 게이트 · **M4** 채널 deref URL스킴/`TWIN_CH_` 한정(비밀 deref 차단) · **M6** 워크리스트 enrich 실패 시 본인환자 보존 · M1 SSE 상한 원자화 · M2 HW 자기방어 · L1 alerts swallow 로깅 · L4 에스컬레이션 발송결과.
- 보강 테스트 8건 + 아바타 6건 신규 → **171 passed · ruff clean · next build ok**.

---

## [v1.6.0] 2026-06-11 — 확장 v2 (X1~X9: 예측·실시간·라우팅·거버넌스)

> 3개 사이클(P1·P2·P3) + 후속 웹 UI를 순차 완주. plan §3 X1~X9 전 항목 라이브.
> 무의존(현 VM·기존 연동 범위 내) · 비PHI · 무영향 불변식 유지. 테스트 157/157 · ruff clean.

### P1 — 예측·실시간 (Match 96%)
- **X1 운영 단기예측**: `forecast.py`(numpy 자체 Holt-Winters — statsmodels 미도입, §9 컨틴전시), naive 폴백+"축적 중" 정직 표기, MAPE 백테스트. 워커 15분 캐시 → `GET /kpi/forecast`(6/12/24h 절단) · `forecast_bed_saturation` 알림 · 대시보드 CI밴드 스파크라인+포화 ETA
- **X2 환자 위험 궤적**: `risk/trajectory.py`(24h 기울기+EWMA·severity), `patient_risk_deteriorating` 알림, 워크리스트 악화 가중, `kpi/patients?metric=risk_heatmap`, Patient-360 ↗악화 배지. 적응 미적용(소아) 사유 표준화 제외
- **X3 SSE 실시간**: `/stream/dashboard`(Redis 버전키 변경감지·인증·상한20·30분 수명), 웹 EventSource+15s 폴링 폴백, ack/resolve 즉시 반영
- **S1/S2**: ops-summary `beds` 블록 · `twin_states` 보존정책(30일 다운샘플·730일 삭제)

### P2 — 운영 효용 심화 (Match 98%)
- **X4 알림 라우팅**: `AlertRule`/`AlertChannel`/`AlertDispatch` + `alert_dispatch.py`(glob 매칭·quiet_hours mute·Redis TTL dedup·`first_seen` 에스컬레이션). **Apprise** 다채널, 규칙0개 시 기존 webhook 폴백. 관리자 CRUD·발송이력. (web: `/alert-rules`)
- **X5 운영 브리핑**: `briefing.py`(비PHI 집계), 워커 cron(`briefing_tz` KST 07:00/19:00), `/briefing`·export md/csv(`{admin,clinician,doctor}` 게이트), 대시보드 접이식 카드
- **X6 시뮬 시나리오**: or_capacity·er_surge(PACER ICU 구속)·ward_transfer + **OR-Tools CP-SAT** 수술실 스케줄(`or_optimize`, 워커 한정 import). 시나리오 라이브러리·A/B 비교(동일타입 422). (web: 대시보드 A/B 비교 패널)

### P3 — 지식·기기·거버넌스 (Match 98%)
- **X9 감사 이상탐지**: `audit_anomaly.py`(burst·volume·offhours 규칙, 화이트리스트, DB 집계만=비PHI). `audit_anomaly` 알림 + **관리자 채널 코드 강제**(`blocked_channel`). `/audit/anomalies`(관리자), 워커 5분잡. (web: 감사 이상탐지 카드)
- **X7 RAG 팀공유+근거**: `knowledge` scope=team(`ns=team:{dept}` 경계격리·업로더만 삭제) + `evidence.py`(비PHI 위험키워드→공유KB 근거, opt-in·캐시). SBAR `/handoff?evidence=true`(환자 식별자 AI 미전송). (web: SBAR 근거 결합 버튼)
- **X8 기기 정밀화(데이터 한정·정직)**: pdm 고장률 가중(failure/maintenance) · `kpi/devices?metric=availability`(상태비율·"가동시간 아님" 명시) · `maint_schedule` What-if. ⚠️ HIS 사용/배정 필드 부재로 진성 사용강도 보류(HANDOFF 추적)

### Added (의존성·인프라)
- `apprise==1.9.3`(BSD-2, 알림 전송) · `ortools==9.11.4210`(Apache-2.0, CP-SAT)
- Alembic **0004**: alert_rules·alert_channels·alert_dispatches·sim_scenarios(라운드트립 검증)
- 메트릭: `twin_forecast_*` · `twin_states_rows/pruned` · `twin_alert_rules_active`·`dispatched_total{result}`·`escalated_total` · `twin_briefing_generated_total` · `twin_audit_anomalies_active`

### Fixed
- (라이브 발견) `maint_schedule` 워커 분기 누락 → DES 오라우팅(KPI None) 수정 + 회귀방지 테스트

### Notes
- 외부 추적: HIS 소액션 3건(A4 종단) · HANDOFF #5(X8 사용/배정 필드) · #6(X7 AI 팀 ns go/no-go) · Phase4 GPU
- 운영 관찰(2026-06-11): 워커 잡 6종 정상, icu/er 예측 1.99일(2.0일 임계 임박→HW 전환), `twin_states` 129MB/241k행(디스크 178GB 여유)

---

## [2026-06-10] - E7 보안·거버넌스 성숙 (감사·세션)

### Added
- AuditLog 모델: PHI 접근 감시(actor_uid·actor_role·action·resource·endpoint·source_ip)
- DBAuditHandler: 기존 audit.info 무수정 영속화 (contextvar actor, parse_phi_access)
- GET /api/v1/audit/logs: 감시 로그 조회·필터(actor·resource·endpoint·since/until)·페이지
- GET /api/v1/audit/stats: 감시 요약(총건수·by_actor·by_endpoint·by_role)
- GET /api/v1/audit/export: ATNA XML(RFC3881) 및 CSV 내보내기(SIEM/스프레드시트)
- require_admin() 게이트: X-Twin-Role=admin 인증(403 거부)
- verifySession()/issueSession(): 세션 HMAC-SHA256 검증·발급 (safe_eq 타이밍 방지)
- middleware: X-Twin-User/X-Twin-Role → contextvar actor 세팅
- /metrics: twin_audit_persisted_total·twin_audit_persist_failures_total 노출
- 테스트 7건: 파싱·actor contextvar·CSV·ATNA escape·비PHI무시·카운터
- Alembic 0003: audit_logs 테이블·5개 인덱스(ts·actor_uid·action·resource·compound)

### Changed
- 프록시 역할 추출: split → HMAC verifySession 기반(신뢰 단일점 제거)
- install_db_audit_handler(): 전역 로그레벨 무관 INFO 고정(컴플라이언스)

### Fixed
- 감시 유실 비가시: 메트릭으로 적재 성공/실패 추적
- ATNA XML 인젝션 방지: escape()/quoteattr() 엄밀화
- 감시 실패 시 요청 차단 없음 (best-effort try-except)

### Metrics
- Design Match Rate: 94% (≥90% 기준 통과)
- Gap: 0건 미구현
- Invariants: 0건 위반 (무영향·하이브리드PHI·정직한 한계)
- Test Coverage: 7건 + 40건 비DB 전체 통과
- Deep Defense: 3건 권고 즉시 반영 (신뢰·메트릭·이스케이프)

### Dependencies
- External: 동의 게이트(HIS Q2), IEC 62304(규제 Q3), 동시세션 정책(차기)
- Deployment: Alembic 0003 upgrade 필요

---

## [2026-06-10] - E6 생체 트윈 확장

### Added
- cardiac_action_potential: ERP(불응기) 기반 심근 활동전위 모델 (1:1/2:1 캡처 임상 재현)
- calibrate_cardiac_ap: 환자 HR → stim_period 자동 캘리브레이션
- respiratory_0d: 호흡 0D 모델 (분당환기·기도압 파형)
- renal_pk: 신장약동학 모델 (eGFR 보정 클리어런스·약물 축적)
- GET /organ/stream: SSE 실시간 스트림 (활력 틱·박동·호흡)
- POST /organ: 다장기 What-if 시나리오 API (4모델 화이트리스트)
- GET /icu: ICU 캘리브레이션 동봉 (HR → cardiac_ap 자동)
- organ/page.tsx: 다장기 UI 패널 (4모델 탭·파형·라이브 토글)
- SSE 무버퍼 프록시: Next.js 버퍼링 제거 → 지연 최적화
- 테스트 6건: cardiac_ap/respiratory/renal_pk 신규 단위/통합 테스트

### Changed
- FitzHugh-Nagumo 구현 교체: 선행 capture_ratio=0 버그 → ERP 기반 활동전위 모델
- organ.py: 4모델 디스패치 통합 인터페이스
- /icu 라우터: vitals 기반 자동 cardiac_ap 캘리브 첨부

### Fixed
- Cardiac AP 자극 미캡처(capture_ratio 항상 0) 근본 해결
- SSE 버퍼링 지연 문제 (Next.js 프록시)
- ECG vs 활력 틱 범위 명확화 (설계 정합)

### Metrics
- Design Match Rate: 96% (≥90% 기준 통과)
- Acceptance Criteria: 3/3 충족
- Invariants: 0건 위반 (무영향·하이브리드PHI·정직한 한계)
- Test Coverage: 33+6건 통과

### Dependencies
- External: GPU/Pulse/openCARP (v2.0로 보류)
- Precondition: E0(적응 가드레일) 선행 권장

---

## 다음 예정

- E9 CI 파이프라인 (v1.2 item 9, 병렬)
- 동의 게이트 HIS 협조 (v2.0 item 2, Q2)
- GPU 풀3D (v2.0, 기간 TBD)
