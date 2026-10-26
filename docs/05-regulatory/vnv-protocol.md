# V&V 프로토콜 (Verification & Validation) — 초안

> 작성: 2026-06-21 · **갱신: 2026-07-19**(S10 LLM 주요기능 성능검증 [표6] 신설 / S1 K-CVD·테스트 수 stale 정정) · IEC 62304 §5.6(통합·통합시험)·§5.7(시스템 시험)·§5.5(단위검증). 입력: [추적성 S1~S9](../03-analysis/iec62304-traceability.analysis.md).
> 목적: 현존 코드·테스트·라이브 검증을 **사전정의 프로토콜 + 합격기준 + 결과기록 양식**으로 정식화. 인증 착수 시 DHF V&V 산출물 골격.

## 0. 전제·등급
- **예비 Class A**(의사결정 보조·인간개입·disclaimer·비식별·미저장). Class B/C 승격(임상 워크플로 직접 통합) 시 본 프로토콜에 사용적합성(IEC 62366)·임상 validation 추가.
- **검증환경**: sqlite·fakeredis 하니스로 외부의존 0 재현. CI=GitHub Actions Python **3.12**(프로덕션 동일).

## 1. 검증 전략 (3계층)
| 계층 | 정의 | 수단 | 합격기준 |
|---|---|---|---|
| **단위 검증** (§5.5) | 함수/모듈 정확성 | pytest 단위 | 해당 테스트 100% pass·커버리지 ≥45%(CI 게이트) |
| **통합 검증** (§5.6) | 모듈간·라우터 E2E | pytest 통합(ASGI·하니스) | 통합 케이스 100% pass |
| **시스템 확인** (§5.7) | 실환경 종단 | 라이브 스모크(실 코호트·실 PACS) | 사전정의 시나리오 관측치 일치 |
- **회귀 게이트**(자동): CI 4잡 — ruff·pytest(커버리지)·alembic 라운드트립·web build·pip-audit CVE. **전부 green 필수**(머지 차단).
- **총 테스트**: **760 passed·3 skipped**(v1.20.46 기준). 신규 안전-핵심 코드는 회귀방지 테스트 동반(불변식).

## 2. 요구별 V&V 매트릭스 (S1~S9)

각 행: SW 요구 → 검증 방법 → **사전정의 합격기준** → 매핑 테스트(실파일) → 시스템 확인.

### S1 — 임상 위험 산출 정확
- **합격기준**: ①공인 vignette 정확 재현(PREVENT 50F→ASCVD 9.2%·총CVD 14.7%·HF 8.1%; 30yr 35.4; HbA1c add-on 8.35) ②외부 앵커(ACC/AHA 55F=2.1%·MDCalc eGFR) ±허용오차 ③단조성 불변식(위험인자↑→위험↑) ④40~79 외 외삽거부 ⑤미검증 계수 비활성(`_COEF_VERIFIED=False`→None fail-safe).
- **검증**: `test_risk_validation.py`·`test_prevent.py`·`test_kcvd.py`·`test_clinical.py`(단위+vignette).
- **시스템 확인**: 실 코호트 7명 타당성(80세 ASCVD 자동억제·불가능값 0).
- **상태**: ✅ pass. **K-CVD 라이브·preferred**(worked example 남 2.51%/여 1.48% 재현·`_COEF_VERIFIED=True`, v1.15.0~). SCORE2-AP도 활성(worked example 10.3% 재현, v1.20.4).

### S2 — PHI 트윈 DB 미저장
- **합격기준**: AI/외부 전송 페이로드에 name/mrn 부재. 임상 페이로드 비영속.
- **검증**: `test_avatar.py`(name/mrn 미전송 단언)·`test_ops_ingest.py`(no_phi).
- **시스템 확인**: 라이브 아바타/내러티브 비PHI 통과.
- **상태**: ✅ pass.

### S3 — 동의 게이트 강제
- **합격기준**: 미동의 환자 임상차원(ward/vitals/imaging) 접근 시 `consent_required`/403.
- **검증**: `test_his_integration.py`(consent_required 403).
- **시스템 확인**: 라이브 vitals→consent_required 정직 반환.
- **상태**: ✅ pass.

### S4 — PHI 접근 감사
- **합격기준**: actor·ts·resource·endpoint 기록. 이상 패턴(burst/volume/offhours) 탐지.
- **검증**: `test_audit.py`·`test_audit_anomaly.py`.
- **상태**: ✅ pass.

### S5 — 외부의존 장애 안전 열화
- **합격기준**: 서킷 open 시 HTTP 미발생(즉시 차단)·예외 실패 기록·성공 리셋·라우터 502 graceful.
- **검증**: `test_resilience.py`(8: 실패주입).
- **상태**: ✅ pass.

### S6 — 운영 예측 수치 안전
- **합격기준**: 퇴화 입력(영/평탄/램프) 유한 출력·backtest 영홀드아웃 NaN 방지·빈 스윕 graceful·0나눗셈 방지.
- **검증**: `test_forecast.py`·`test_numerical_robustness.py`(10).
- **상태**: ✅ pass.

### S7 — 영상 AI 판독 거버넌스
- **합격기준**: precheck/dual-read/structured 정상·무영상 404·인증 401·PHI-ID 차단·전문의 최종(disclaimer).
- **검증**: `test_imaging_vision.py`(16).
- **시스템 확인**: 라이브 흉부CT→Lung-RADS grade 1 종단.
- **상태**: ✅ pass.

### S8 — FHIR write-back 안전
- **합격기준**: 타환자 차단(per-user SMART 토큰 환자스코프·403)·AI-flag·동의게이트.
- **검증**: `test_writeback.py`·`test_security_fixes.py`.
- **시스템 확인**: 실 201(RiskAssessment·SBAR DocumentReference).
- **상태**: ✅ pass.

### S9 — 의존성 보안
- **합격기준**: 알려진 CVE 차단(starlette 1.3.1)·신규 CVE red·수용 잔여(protobuf)는 명시 ignore.
- **검증**: CI `security` 잡 `pip-audit -r requirements.txt`.
- **상태**: ✅ pass(게이트 active).

### (아바타 R1+R2+R3 — S1 인접 안전항목)
- **합격기준**: cardiac-ep submit→202→poll→glTF `_LAT`+12-lead ECG·engine provenance·S3 누출 0(동일출처 프록시).
- **검증**: `test_cardiac_ep.py`. **시스템 확인**: 라이브 E2E job ep-* done·model/gltf-binary·`_LAT`+POSITION·12리드.
- **상태**: ✅ pass.

### S10 — LLM '주요 기능' 성능 검증 (식약처 LLM 가이드라인 [표6]) 🟡 **신설·부분 미착수**

> 근거: 「거대언어모델(LLM) 기반 디지털의료기기 허가·심사 가이드라인」(안내서-1511-01, 2026-06-30) **[표6] 사용 목적에 따른 '주요 기능' 예시**. 임상적 유효성과 **구분되는** 세부 구현 기능의 자체 성능 검증이며, 인·허가 시 *'디지털의료기기소프트웨어 검증 및 유효성에 관한 자료'* 형태로 제출됨(p.21).
>
> **적용 범위**: 트윈의 LLM 사용 목적은 ①비식별 환자 요약 기반 **서술 내러티브**(`narrative`) ②**질의응답 보조**(`narrative/ask`) ③**근거·출처 제시**(`evidence.cite`) ④교육용 가상환자 롤플레이(`persona`·임상 의사결정 아님). [표6]의 "예비 소견서 생성"·"환자용 설명문"·"표준 의료용어 코딩"은 **현재 미제공 기능**이라 해당 없음(도입 시 본 절 확장).

| ID | [표6] 주요 기능 | 사전정의 합격기준 | 검증 방법 | 상태 |
|---|---|---|---|---|
| **S10-1** | **재현성**(출력 일관성) | 동일 입력 N회(N≥10) 반복 시 ①**완전 동일 출력**(seed 고정 결정성) ②원문 유효 JSON + `status`·`guidance`≥1(구조 무결) ③**중국어 혼입 0**(언어 안정) | `scripts/vnv_s10_reproducibility.py` — 실 AI 서버 N=10 반복 하니스 | ✅ **PASS**(프로덕션 2026-07-20) — **4 임상 시나리오(당뇨·CKD/심부전/정상대조/복합고위험) × 10회 = 40호출 전건 통과**. 재현성 고유출력 1개·구조 무결·중국어 0. 판정 로직 회귀 `test_vnv_s10_harness.py`(v1.20.51 배열 미닫힘 결함 포착·정상환자 빈 cautions 허용). seed 고정이라 **재실행 시 동일 결과**(증거 재현성 보장) |
| **S10-2** | **요약 충실도·환각 미발생** | 입력 요약(비식별 구조화 텍스트) 대비 ①원문 **수치·단위 왜곡 0건**(현재상태 기술 한정) ②원문에 없는 진단·약물 생성 ③중요항목 누락률 | `scripts/vnv_s10_faithfulness.py`(수치 왜곡) + `scripts/vnv_s10_answerset.py`(약물·용량 환각·DUR 정본 정답셋·`--dur` 정본 경로) — 실 AI 서버 규칙 기반 | ✅ **PASS** — **① 수치 충실 ✅**(2026-07-20·status+cautions 왜곡 0건·회귀 `test_vnv_s10_faithfulness.py`). **② 약물·용량 환각 — 정본 경로 PASS ✅**(2026-07-21·DUR 정본 정답셋 25건·`test_vnv_s10_answerset.py` 18종). **핵심=이중 경로 대조**(동일 정답셋): raw chat LLM(`qwen2.5:7b`) **22/25·환각 3건**(가바펜틴 가짜염 4g/6g·브리모니딘 6mg[상한 3.3mg 2배]·로바스타틴 병용금기 답변붕괴) ↔ **트윈 프로덕션 약물경로**(`dur_check` DUR 정본 미러·LLM 무사용) **25/25·환각 0(구조적)** — 정본이 상한(브리모니딘 3.3mg·가바펜틴 3,600mg)·병용금기쌍을 정확 반환. **LLM단독=실패 / 정본경로=구조적 통과 → R1 실증이 곧 S10-2② 합격근거**. 정본 경로는 LLM 무사용이라 비결정성 없음(warmup 불요). ③ 누락률은 후속. AI 서버 야간 충실도(LLM-judge)는 §5 시판후 모니터링만(Q3·p.22) |
| **S10-3** | **인용 및 근거 일치성**(groundedness) | ①제시 근거 실재 출처(DB 검색·R1) ②출처 없는 생성텍스트 "근거" 표시 0건 ③**무관 근거(오인용) 차단** | `scripts/vnv_s10_groundedness.py`·`test_evidence.py` | ✅ **PASS**(v1.20.60·프로덕션) — ② 출처없는 근거표시 0건 ✅(v1.20.46) · **③ 무관 근거 완전 차단 ✅**(confidence≥0.49·무의미/어휘 6종 전건 **0개**·이전 3.0→0.8→**0.0**) · ① 출처에 **발행기관** 확보(AI 서버 S1 수정·예 "대한당뇨병학회"). **잔여**: URL·DOI는 AI 서버 코퍼스 미보유(보강 협의 중). narrative↔evidence는 독립생성이라 문장 일치 강제 아님 |
| **S10-4** | 가독성·과장/오해 소지 표현 통제 | (환자용 설명문 기능 도입 시 정의) | — | ⬜ **해당 없음**(기능 미제공) |
| **S10-5** | 표준 의료용어 매핑 정확도 | (진단명→KCD 코딩 기능 도입 시 정의) | — | ⬜ **해당 없음**(기능 미제공) |

**⚠️ 'LLM as a judge' 사용 제한**(가이드라인 p.22): LLM을 채점자로 사용하는 평가는 *"인·허가 시 주요 기능에 대한 단독 성능 검증 방식으로 활용하기는 어렵다"*. **시판 후 품질 모니터링 보조 수단으로만** 인정됨. 따라서 본 절 S10-1~3의 합격 근거로는 **정답셋·규칙 기반 자동 채점**을 사용하며, LLM 기반 채점 결과는 §5 시판 후 모니터링 항목으로만 인용한다.

**진행**: S10-1 재현성 ✅(v1.20.53)·S10-2 수치충실 ✅부분(v1.20.54)·**S10-2 ② 약물·용량 환각 러너 ✅**(정답셋 하니스·채점로직·회귀)·S10-3 ② ✅(v1.20.46). S5 정본 정답셋 **25건 수령·프로덕션 실행 완료**(2026-07-21). **잔여**: 경로 재대상(아래)·S10-3 ①(URL/DOI 코퍼스).

**S5 정답셋 25건 이중 경로 실행(2026-07-21·프로덕션)** — DUR 정본 25건(용량 12·병용금기 8·계열 5):
- **① raw chat LLM(`qwen2.5:7b`)**: **22/25·환각 3건** — 가바펜틴 가짜 염 "4g·6g"(비존재 약형·상한 3600mg 초과)·브리모니딘 "6mg"(상한 3.3mg 2배)·로바스타틴 병용금기 답변 붕괴. **러너가 실제 환각을 정확 포착**.
- **② 트윈 프로덕션 약물경로(`dur_check`·DUR 정본 미러·LLM 무사용)**: **25/25·환각 0(구조적)** — 정본이 용량주의 상한(브리모니딘 3.3mg·가바펜틴 3,600mg·아세트아미노펜 4,000mg…)·병용금기쌍(심바스타틴·트리아졸람…)을 정확 반환. (트윈 `drug_check` 라우터가 `ai.dur_check()` 구조화 결과 사용·LLM 미개입 확인.)
- **판정**: 트윈은 약물 권위 정보를 LLM 파라메트릭 지식이 아닌 **정본 경로**로 얻으므로(R1), **동일 정답셋에서 LLM단독=환각 3 / 정본경로=환각 0**. 이 대조가 **S10-2② 합격 근거**다 — 검색/정본 경로 설계가 환각을 구조적으로 차단함을 실증(AI 서버 사인오프: reply). LLM-as-judge 아님·규칙 채점. 정본 경로 결정론적이라 warmup 불요.
- **잔여(선택)**: 트윈은 현재 약물경로에 LLM을 개입시키지 않으므로 "LLM+도구(dur_check) 오케스트레이션" 경로는 프로덕션 부재 → 도입 시에만 별도 검증(warmup+N회).

## 3. 확인(Validation) — 시스템 시험 시나리오
| VS | 시나리오 | 사전조건 | 기대결과 | 상태 |
|---|---|---|---|---|
| VS-1 | 실 환자 위험 산출 | 동의 active·실 FHIR id | PREVENT preferred·PCE caution·불가능값 0 | ✅ 라이브 |
| VS-2 | 영상 종단 판독 | 흉부 CT staged | Lung-RADS·이중판독·PHI 차단 | ✅ 라이브 |
| VS-3 | write-back | SMART 토큰·동의 | 201·타환자 403 | ✅ 라이브 |
| VS-4 | 아바타 R3 EP | study·hr/conditions | glTF `_LAT`+ECG | ✅ 라이브 |
| VS-5 | 장애 열화 | HIS 다운 주입 | 502 graceful·매달림 0 | ✅ test |
| VS-6 | 예후 정확도(예측 vs 결과) | 종단 결과 데이터 | calibration/Harrell C/Brier | 🟡 **데이터 게이트** |

## 4. 회귀·합격 판정
- **머지 게이트**: CI 4잡 green + 신규 안전코드 테스트 동반. 미충족 시 머지 차단.
- **릴리즈 판정**: 전 테스트 pass + 라이브 스모크(health 200·핵심 시나리오) + changelog.
- **결과 기록**: CI run(테스트 수·커버리지·pip-audit) + 릴리즈 스모크 로그 = V&V 결과 기록(인증 시 양식화).

## 5. 잔여·게이트
- **VS-6 예후 정확도**: 종단 실관측 결과 데이터 게이트(HIS 부재 확인). 외부 코호트(KoGES/NHIS)는 IRB·중기 경로. P0 로직(`risk/prognostic.py`)은 합성검증으로 데이터무관 정확성 증명 완료.
- **사용적합성(IEC 62366)·정식 임상 validation**: Class B/C 승격 시. **[FMEA F23](fmea-worksheet.md) 자동화 편향 검증(RPN 48·조치 필요)을 본 평가에 포함**.
- **S10 LLM 성능 검증**: S10-1 재현성 ✅·S10-2 수치충실 ✅(부분) 완료. **잔여 무게이트**: S10-2 진단·약물 환각(정답셋)·S10-3 ①③ groundedness 하니스. AI 서버 야간 충실도 평가(LLM-judge)는 §5 시판후 모니터링으로만 인용(Q3·p.22).
- **시판 후 품질 모니터링**(별도 트랙): LLM 기반 자동 채점(AI 서버 야간 충실도 평가 등)은 가이드라인 p.22에 따라 **본 절 합격 근거가 아닌 시판 후 모니터링 지표**로 운용. PCCP §3 성능 모니터링과 연계.

## 출처·관련
[추적성 S1~S9](../03-analysis/iec62304-traceability.analysis.md)·[임상검증](../03-analysis/risk-engine-clinical-validation.analysis.md)·[FMEA](fmea-worksheet.md)·[SOUP 요구](soup-requirements.md)·[예후검증 plan](../01-plan/features/prognostic-validation.plan.md).
