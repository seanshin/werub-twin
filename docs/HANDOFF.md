# 메디컬 디지털 트윈 — 외부 핸드오프 패키지

> 라이브: https://twin.example.org · 작성: 2026-06-09 · 갱신: 2026-09-03(v1.20.88) · 전체: [00-PROJECT-OVERVIEW](00-PROJECT-OVERVIEW.md)

## 우선순위 요약
| 우선 | 수신 | 항목 | 영향 |
|:---:|------|------|------|
| ✅ 종단 | HIS팀 | **A4 write-back 실 201 종단 완료**(2026-06-11) — RiskAssessment·SBAR DocumentReference | A4 마감 |
| 🟢 신규 | (트윈 무의존) | **X8 진성 정밀화** — HIS EquipmentUsageLog(usageHours·patientCount) 확보로 사용강도 가중 가능 | 기기 트윈 |
| 🟡 신규 | HIS팀 | **흡연 상태 노출**(#7) — 심혈관 위험엔진(PCE·PREVENT·K-CVD·SCORE2-AP) 마지막 가정값. SBP·BMI는 v1.13.3 실측 배선 완료 | 위험 정밀화 |
| 🟡 대기 | 의료진(실사용) | **SMART 종단 왕복 1회 확증** — JWKS 검증 경로는 계약 테스트 14·실 HIS 키 스모크·prod 도달성까지 확인했으나, **실 HIS에서 의료진이 launch하는 종단 왕복은 미실행**(HIS 로그인 세션 필요·twin-web은 요청 로그 미기록이라 자체 확인 불가). 실사용 1회 진입이 최종 확증 | SMART 로그인 확증 |
| ✅ 종결 | AI서버팀 | ~~식약처 LLM 가이드라인 4차 S1~S6~~(2026-07-21 양측 사인오프) — S1 출처·S2 confidence·S3/S4 모델카드·S5 정답셋(정본 dur_check 25/25 PASS)·S6 캐시 원인. 잔여는 **식약처 유형①/② 판정**(질의서 완비·제출은 조직 결정) | 규제 트랙 마감 |
| 🟡 신규 | (트윈 무의존·사람-액션) | **SCORE2-AP 계수 전사** — SCORE2 2021 계수+2025 AP supplement 한국 스케일+worked example(K-CVD 패턴). 스캐폴드 라이브(fail-safe) | 다모델 패널 확장 |
| ✅ 종단 | AI서버팀 | **환자 아바타 공동 완성 — R1 생리+R2 형상+R3 심장 EP 전부 라이브**(v1.14.0). cardiac-ep(표면 `_LAT`+12-lead ECG) E2E·다장기 메시(폐·신장·간·심장). 잔여=심장 FOV CT 시 정밀화(#2) | 환자 특이 아바타 완성 |
| ✅ 통합 | AI서버팀 | **신규 의료 API 4종 트윈 연결(v1.9.0)** — physiology/stream·DUR 정본·ADR·medical-law RAG | 아바타·약물안전·규제 |
| ✅ 완료 | HIS팀 | 모니터링 통합(A1) · 동의 API(A2) · 일반병동 활력(A3) · 딥링크/SMART/write-back 트윈측(A4) | 운영·규제·확장 |
| ✅ 완료 | AI서버팀 | RAG 개인별 격리(v2.87.0) + **팀공유 ns 라이브 확정(2026-06-11)** | 의료진 지식·X7 |
| 🟢 전략 | 인프라/예산 | GPU/HPC(Phase4) | 풀3D 장기트윈 |
| 🟢 전략 | 규제/임상 | IEC 62304·SaMD | 임상 적용 |
| 🟢 비긴급 | 운영(보안) | sudo 비밀번호 교체(개발서버) | 자격증명 위생 |

> ✅ **완료(LIVE)**: A1 모니터링 · A2 동의 게이트 · A3 일반병동 활력 · A4-1 딥링크 · A4-2 SMART · **A4-3 write-back 실 201 종단 완료(2026-06-11): P2026-0001 RiskAssessment `a2cf30d2…`·SBAR `5073c08b…`**(동의 active·AI-flag·application/json). **A4 전체 마감.**

---

## 🟢 보안 (운영자 — 비긴급, 개발서버)

## ✅ HIS팀 — A4 write-back 종단 완료 (2026-06-11, HIS 회신 후 실 201 검증)
> HIS 회신: A4 마감 게이트 3건 모두 HIS측 준비 완료. 실제 막혔던 원인 = ① 잘못된 MRN(P2026-000b는 DB 부재, 오타) ② Content-Type(트윈은 이미 application/json 전송).
```text
✅ #1 성인 동의자: P2026-0001(68세, FHIR id …d00001) AI 동의 active 확인.
   → RiskAssessment write 실 201: id a2cf30d2… (status final, 2 예측: ASCVD-PCE·UKPDS56·CKD-EPI).
✅ #3 SBAR DocumentReference: 실 201: id 5073c08b… (status current, type SBAR).
   (HIS가 이미 구현·배포 — "곧 예정"이 반영됨. RiskAssessment와 동일 패턴 연결됨)
✅ #2 CT 볼륨 정합 해소 완료(2026-07-13·PACS Path A): P2026-0008 흉부 CT UID …243287에 실 133슬라이스
   CT 볼륨 정합 적재(기존 고아 US 슬라이스 대체·데모 CT …243062 보존). **트윈 E2E 검증**: twin_imaging
   (P2026-0008)→CT …243287 · volume_sanity(…243287)=ok/CT/133 · Orthanc DICOMweb 접근 정상. → AI R3
   정밀 심장 메시 입력 언락. (HIS 메타 240 inst 기록이나 실콘텐츠 133 CT — 트윈은 UID+volume_sanity로
   매칭·무해.) ★함정: Orthanc modify는 기존 환자 MainDicomTags 전부 일치 필요·Study 쿼리에 Modality
   넣으면 0 오탐. 이하 원 이슈 기록(참고) ↓
🟡 #2 DicomStudy 적재 불일치(2026-06-18 재점검): HIS DicomStudy가 이제 P2026-0008에
   "흉부 CT" studyUID=…243287 을 노출하나, 트윈 Orthanc 교차검증 결과 해당 UID는
   **단일 US(초음파, desc "IAS FEN2") 인스턴스**로 해석됨(download_ct_series=1슬라이스).
   = StudyInstanceUID↔Orthanc 실콘텐츠 정합 깨짐(실 CT 볼륨 아님 → lungs 메시 종단 불가).
   → [HIS 요청] P2026-0008 흉부 CT를 실 다중슬라이스 볼륨으로 Orthanc 적재 + DicomStudy UID 정합.
     (현재 데모 PACS …243062 만 유효한 CT 볼륨. CR …243220 흉부 X-ray는 기존대로 링크됨.)
   ✅ [트윈 견고화 2026-06-27] `OrthancClient.volume_sanity` 추가 — stage_ct가 다운로드 前
     studyUID↔Orthanc 정합 점검(CT/MR 볼륨 존재·슬라이스 수). 불일치(US 1장 등) 시 **명확 에러**
     (모달리티×인스턴스 명시)로 조기 실패 → 깨진 1슬라이스 메시 생성 방지. download_ct_series도
     CT/MR 모달리티만 선택(US/CR 오선택 차단). HIS가 UID 정합하면 즉시 통과. (619 passed)
※ write 검증은 서비스 토큰(client_credentials)으로 실 201 확인. per-user SMART 토큰 계층(IDOR)은
  브라우저 OAuth launch 필요 — 보안 래퍼는 이미 구현·테스트 완료(test_security_fixes).
※ Content-Type: application/json 필수(fhir+json→NestJS 400) — 트윈 writeback.py 이미 준수.
```
### 4. ✅ FHIR Bulk `$export` — HIS 미지원 회신 → 온디맨드 유지(무영향). 종결.
### 5. ✅ 기기 사용 필드 — HIS 노출 완료(PR #88) → 트윈 결선 완료(2026-06-27)
```text
✅ HIS가 equipment GET :id에 usageLogs + usageSummary{sessions·totalHours·totalPatientCount·
   lastUsedDate·byDepartment} 노출(실측 확인). 
✅ [트윈 결선] equipment_ingest가 usageSummary 소비 → ①device 트윈 상태에 실가동 데이터(usageHours·
   usageSessions·usagePatientCount·usageLastUsed·usageByDepartment) 노출 ②PdM 사용강도 가중
   (pdm.score: usage_ref_hours에서 full weight·상한 pdm_usage_weight=0.15, sessions=0이면 무영향).
   현재 CT 등 usageLogs 빈 배열(sessions=0)이라 무영향 — 사용 기록 쌓이면 자동 가중. (613 passed)
```
### 7. ✅ 흡연 상태 — HIS 신설 노출(PR #88) → 트윈 결선 완료(2026-06-27) ⚠️정정 2026-07-13
```text
⚠️ [정정 2026-07-13·HIS 회신] 실 경로는 **내부 트윈 프록시**(/api/v1/twin/vitals.smokingStatus)뿐 —
   FHIR /Observation/smoking-status/:id 경로는 미실현(트윈 _smoker_from_obs 파서는 사전배선만·미수신).
   기능 무영향(twin_vitals 프록시로 흡연 소비 정상). 아래 "2경로"는 실제 1경로(프록시)로 정정.
✅ HIS가 Patient.smokingStatus(CURRENT/FORMER/NEVER/UNKNOWN) 신설 → twin_vitals.data.smokingStatus
   프록시 노출(정본). ~~FHIR /Observation/smoking-status/:id~~(미실현·위 정정).
✅ [트윈 결선] risk-projection이 twin_vitals.smokingStatus 소비 → CVD 위험엔진(PCE·PREVENT·K-CVD)
   결선(CURRENT→흡연·FORMER/NEVER→비흡연·UNKNOWN→가정 유지). project.smokerAssumed 표면화.
   현재 대부분 UNKNOWN(e2e 후 원복)이라 가정 유지 — 흡연상태 입력 시 자동 결선. (613 passed)
⚠️ (구) 심혈관 위험엔진은 흡연 가정(흡연자 과소추정)이었음 → 본 결선으로 해소.
→ [HIS 요청] 흡연 상태 노출 — FHIR Observation(LOINC 72166-2 Tobacco smoking status, social-history
   category) 또는 twin_vitals/환자요약에 흡연여부(current/former/never). 노출 시 트윈 즉시 전 엔진 결선(무의존).
   ※ SBP·BMI는 twin_vitals(A3)에 이미 있어 v1.13.3에서 실측 배선 완료 — 흡연만 잔여.
✅ [트윈 사전배선 완료 2026-06-27] 트윈 파서(`patients._smoker_from_obs`)가 Observation의
   valueCodeableConcept를 읽도록 사전배선됨 — HIS는 **둘 중 아무 형식**으로 노출하면 plug-and-play:
   ① SNOMED: current(449868002·428041000124106·77176002·428061000124105·428071000124103) / former(8517006) / never(266919005)
   ② text: "current"·"former"·"never" 포함 문자열.
   부재 시 비흡연 가정(현행)·behavior-preserving. 결선 시 project()에 smokerAssumed=false 표면화. (601 passed)
```
### 8. 🟡 UACR·SDI(선택, PREVENT enhanced add-on) — UACR 위험식 결선 완료·잔여는 HIS 검사 노출/SDI
```text
PREVENT enhanced(HbA1c add-on)는 트윈 HbA1c로 v1.13.2 라이브. UACR·SDI add-on:
- UACR(mg/g): 트윈은 마이크로알부민(mg/L)만 보유 → 요크레아티닌 필요(ACR=알부민/크레아티닌).
  [HIS 요청] **요크레아티닌(mg/dL, LOINC 2161-8) 또는 직접 ACR(LOINC 9318-7)** 노출.
- SDI(사회박탈지수): 환자 우편번호 필요(미보유). [HIS 요청] 비식별 지역코드/SDI.
✅ [트윈 사전배선 완료 2026-06-27] 요크레아티닌/직접ACR 노출 시 트윈이 **정밀 ACR(mg/g) 산출 +
   KDIGO 알부민뇨 단계(A1/A2/A3) + KDIGO CKD 위험범주(eGFR×ACR=low/moderate/high/very-high)**를
   자동 산출(`risk/clinical.acr_mg_g/albuminuria_stage/kdigo_ckd_risk`, project 출력 acr·albuminuriaStage·
   kdigoCkdRisk). 부재 시 None(현행)·behavior-preserving. (608 passed)
✅ [계수 게이트 해제 2026-09-03·v1.20.82] **PREVENT base+UACR·full 모델 결선 완료** — 5차 확장
   검색에서 계수가 오픈소스로 공개돼 있음 확인(PooledCohort coefs_prevent.xlsx acr/full 시트·
   CRAN preventr도 동일 구현, SCORE2-AP CRAN 패턴과 동류). 프로그램 추출(손전사 금지) +
   **Khan 2023 supplement S12 worked example 10건 정확 재현**(테스트 고정). ACR 입력 시
   base+UACR, ACR+HbA1c 시 full(SDI는 한국 부재 → 모델 내장 결측 지표 경로) 자동 선택.
   SDI add-on 단독은 미구현(우편번호 게이트 유지·한국 SDI 부재).
```
### 9. 🟡 Procedure 리소스 노출 — 신규 위험 점수 임상 입력 소싱 (2026-07-13)
```text
배경: v1.20.10~20 신규 점수(Caprini 외과 VTE·Wells PE)가 수술·시술 인자를 임상 입력으로 요구하나
   트윈은 Procedure 미소비(현재 Condition·Observation·MedicationRequest·Encounter만). 트윈에 입력 UI를
   만들면 그림자 기록 → #7/#8 패턴(HIS 노출→트윈 소비)이 정본. 검토: docs/01-plan/clinical-input-sourcing-review.md.
→ [HIS 요청] **FHIR Procedure 노출** `GET /Procedure?subject=Patient/{id}` (R4):
   code(SNOMED/CPT 수술유형·가능하면 major/minor·arthroscopic/laparoscopic 구분)·performedDateTime(최근성)·
   status. 중심정맥관은 Procedure(placement) 또는 Device. 노출 시 최대 언락:
   Caprini(대수술 2점·관절치환/골절 5점·중심정맥관 2점)·Wells PE(부동/수술 ≤4주 1.5점).
🎯 트윈 액션(게이트 개방 후): Procedure 소비 신설 → 수술유형·시술 자동감지(문제목록 패턴 확장).
```
### 10. 🟡 혈전성향 검사 패널 노출 — Caprini 3점 인자 (2026-07-13)
```text
→ [HIS 요청] **Observation(LOINC)**: Factor V Leiden(유전자/기능), 프로트롬빈 G20210A, 루푸스항응고인자,
   항카디오리핀 항체, 호모시스테인, HIT 항체/기능. 정성 결과는 valueCodeableConcept(positive/negative)
   또는 해석 코드로. 노출 시 Caprini 3점 혈전성향 인자 자동(현재 문제목록 텍스트 감지만).
✅ [트윈 사전배선] `_obs_value` 추출 경로 재사용 가능(ACR·흡연 패턴) — HIS 노출 시 plug-and-play.
   부재 시 미충족(현행)·behavior-preserving.
```
### 11. 🟡 정신상태/GCS · 복수·간성뇌증 등급 코딩 (2026-07-13)
```text
① [HIS 요청] 정신상태 — 급성 착란/섬망을 Observation(GCS 총점 LOINC 9269-2, 또는 정신상태 평가)
   또는 Condition(급성 착란 R41.0·섬망 F05) 코드로. 노출 시 CURB-65 착란 자동 + AWOL 섬망 정밀화.
② [HIS 요청] 복수(Condition R18.x)·간성뇌증(Condition K72.x)에 **severity/grade 코딩**(또는 전용
   Observation) — Child-Pugh 복수(none/slight/moderate)·뇌증(none/1–2/3–4) 등급 자동.
✅ [트윈 사전배선 2026-07-13] 트윈이 문제목록에서 복수·간성뇌증·급성 착란 **존재를 자동감지**(Condition
   코드/텍스트) → 감지 시 "임상 등급 입력 필요" 표면화(silent none 가정 → 과소평가 방지). 등급 자체는
   임상 확인(HIS severity 코딩 도래 시 자동). CURB-65 착란은 감지 시 자동 반영. behavior-preserving.
```
### 12. 🟢 간호 이동성 플래그 노출(선택·후순위) (2026-07-13)
```text
→ [HIS 요청] 와상(≥72h)·석고고정·이동제한을 Observation/Encounter로 노출 → Caprini/Wells 부동 인자 자동.
   간호 플로우시트 구조화 필요 → 후순위. 부재 시 임상 입력(override) 유지.
```
### 📨 HIS 회신 (2026-07-13) — #9~12 = HIS 데이터/모델 선결 + 트윈 통합 선결 2건
```text
🔴 #9~12는 엔드포인트 노출이 아니라 HIS 데이터/모델 자체 부재 → HIS측 선결 필요:
  - #10 혈전성향(Factor V Leiden 등) 검사 카탈로그 부재.
  - #9 CVC/Device 모델 없음 · 수술 granularity(major/minor·관절/골절 필드) 없음.
  - #11 Condition severity/grade 필드 없음.
  - #12 와상72h/석고 간호 구조화 없음.
  → 트윈측 액션 없음(대기). 사전배선(#10 추출·#11 존재감지)은 HIS 모델 신설 시 즉시 결선.

✅ [선결 A 해소 + 경로 전환 2026-09-03·v1.20.87~88] **트윈 FHIR read 정본 = SMART Backend
  Services(client_credentials·system/*.read)** — 레거시 서비스계정 Bearer(/api/v1/auth/login →
  /fhir/R4/*)는 HIS 역할 게이트(8-27·staffRoles에 READ 미포함=의도·감사 모델상 SmartAccessLog가
  외부 시스템 정본)로 전 환자 403. 트윈은 레거시 403 시 SMART 폴백·세션 수명 SMART 우선·양방향
  복귀(`clients/his.py::_fhir_get`)로 전환 완료(어느 경로가 살아있든 동작).
  🔴 [신규 게이트] **SMART 허용목록**: Patient·Observation·Condition·Procedure만 노출 —
  **MedicationRequest 403·AllergyIntolerance 403·Encounter 401**(2026-09-03 실측). 이 3종 의존
  기능(약물 DUR 점검·임상탭 약물/알레르기·SBAR 약물행)은 부분 열화(전면 502 아님 — 트윈측
  best-effort 강등 배선 완료). [HIS 요청] 위 3종 SMART 허용목록 추가(읽기 전용·요청 발신됨).

🟡 [정정 B] #7 흡연 — 실제 경로는 FHIR가 아닌 **내부 트윈 프록시**(/api/v1/twin/vitals.smokingStatus)였음.
  → 아래 #7 기록 정정. FHIR /Observation/smoking-status 경로는 미실현(트윈 _smoker_from_obs는 사전배선만).
  기능 무영향(twin_vitals 프록시로 흡연 소비 동작) — 문서 정합만 정정.
```
### ✅ SMART FHIR 연동 완결·라이브 (2026-07-13·v1.20.24~26) — 정본 코드↔시스템 레퍼런스
```text
HIS SmartClient 발급→트윈 env 주입→prod E2E 검증(d00003 Child-Pugh 7/B/MILD/MELD14·d0000f 의식 ALERT·
d00708 CVC). HIS 계산 Child-Pugh/MELD authoritative·GCS/ACVPU→CURB-65 착란·Procedure 마취시간>45분 대수술·
CVC(#447 HAI 한정)→Caprini 라이브. 토큰 3600s·600/min·FHIR id 00000000-0000-4000-a000-000000d0000X.

■ 정본 Observation 코드↔시스템 (HIS 확정·트윈 파싱 정본·모든 obs effectiveDateTime→최신 선택):
  http://loinc.org           9269-2           valueInteger         GCS 총점
  http://loinc.org           80288-4          valueCodeableConcept 의식 ACVPU(ALERT/CONFUSION/VOICE/PAIN/UNRESPONSIVE)
  urn:hospital-run:childpugh child-pugh-score valueInteger(5-15)   Child-Pugh 점수
  urn:hospital-run:childpugh child-pugh-class valueCodeableConcept A/B/C
  urn:hospital-run:hepatic   ascites          valueCodeableConcept NONE/MILD/MODERATE/TENSE
  urn:hospital-run:hepatic   meld-score       valueInteger         MELD
  urn:hospital-run:device    central-line     valueCodeableConcept 유치기구(⚠HAI 감시 한정)
  urn:hospital-run:lab-test  {testName}       valueQuantity/String 검사(LOINC 없음)
  urn:hospital-run:procedure {내부코드}+text  Procedure.code(performedPeriod end 포함→마취시간 파생)
■ 간성뇌증 등급=HIS 미보유 확정(점수 합산만). E2E가 잡은 2건(최신값 선택·시스템 2분리)은 둘 다 트윈측
  사전배선 정정이며 HIS 코드 정상(HIS 수정 불요). 후순위 합의: 혈전성향#10·석고/이동성#12·수술
  granularity(마취시간 우회)·Condition severity(Child-Pugh 우회).
```
### 6. ✅ (P3 후속·완료) AI서버 팀 ns RAG 필터 — **팀공유 라이브 확정** (2026-06-11)
```text
✅ filter={"ns":"team:{dept}"} 팀 경계 격리 라이브 정상 — "미동작 시 개인격리 폴백"이 아니라 팀공유 실제 활성.
GPU E2E: 같은 ns:"team:cardio" owner 다른 2건 → ns 필터 함께 조회(팀공유✅), owner 필터→개인 1건(개인격리✅),
ns:"team:neuro"→neuro만(경계 정확✅). _build_where가 ns를 ChromaDB 동등조건 변환 — 2계층 격리 동작.
※ 검증 중 트윈 실문서(twinkb-…283678)가 이미 ns:team:cardio로 색인됨 확인 → 트윈이 운영서 팀공유 ns 사용 중.
→ 트윈 X7 팀공유 종단 가용(개인격리 안전망 + 팀공유 둘 다). 추가 액션 불필요.
```

### ✅ 완료된 HIS 연계 (참고 — 액션 불필요)
- **A1 모니터링**: HIS prometheus+grafana가 twin-net 스크레이프, 알람 5종(audit_persist_failures·circuit_open·ingest_age·icu_news2_high·er_avg_wait).
- **A2 동의**: HIS `GET /api/v1/twin/consent/:pid` ↔ 트윈 `_check_consent` 배선, 동의 게이트 활성.
- **A3 일반병동 활력**: HIS `vitals`(vitalSigns[]+latestEws) ↔ 트윈 `/organ/ward/{pid}` — 동의환자 P2026-0008 실데이터 캘리브 검증.
- **A4 딥링크·SMART·write-back**: 트윈측 구현·보안검증 완료(per-user 토큰 IDOR 차단, id_token HS256). 상세: [a4-his-deep-integration.design](02-design/features/a4-his-deep-integration.design.md)

## ✅ AI서버팀 (WeRU.B) — RAG 메타데이터 필터 (완료)
```text
✅ 500 해소(v2.86.12) + ✅ metadata filter(v2.87.0) + ✅ **개인별 격리 라이브 검증(2026-06-10)**.
→ 트윈 /knowledge/docs/ask가 filter:{$and:[{owner},{ns}]} 서버측 + 호출측 재필터(안전망).
  E2E: docA 검색→docA 문서만, docB→docB만(교차 누출 0). per-user 인증 없이 owner 전달로 격리.
※ 키 로테이션 적용: AI_API_KEY(Bearer, RAG)·AI_MEDICAL_KEY(X-Medical-Key, medical) 신키로 401 해소.
(선택) AI 부하협의: 트윈 호출 캐싱 적용 중 · 수치 공유 시 레이트리밋/배치 정책 협의.
```

## 🟡 AI서버팀 (WeRU.B) — 환자 아바타 공동 진화 (신규 협의)
> 배경: 트윈 단일 VM=GPU 없음 → 생리·3D 중연산은 **AI 서버(RTX5080) 공동**으로. 트윈=오케스트레이션·환자기록 오버레이·렌더·거버넌스, AI=생리/3D/EP 연산. 기획: [patient-avatar-coevolution](01-plan/features/patient-avatar-coevolution.plan.md). 트윈측 B단계(다장기 3D 아바타)는 무의존 선행.
> ✅ **R2 스테이징 lungs PoC 페치 경로 종단 라이브**(2026-06-12): `POST /imaging/{study}/stage-mesh`(인증·감사) → CT 시리즈 → 비식별 NIfTI.gz·HMAC 서명URL(TTL10분) · `GET /imaging/staged/{token}`(API키 불요·서명 인증, AI 페치). 비식별(NIfTI=DICOM태그 미포함).
> 🔎 **진단 정정**: 데모 PACS의 133슬라이스 CT(studyUID …243062)는 **합성/손상이 아니라 정상 흉부 CT**였음(512²·2.5mm 등간격·HU −2048~3071·폐공기54%/연부21%/뼈2.4% — 실 해부 분포 확정). "크래시"의 진짜 원인은 **dicom2nifti가 전 슬라이스 동시 로드 → twin-api 512MB 컨테이너 OOM-kill**(게다가 cgroup OOM 킬러가 uvicorn까지 동반 살해 위험). → **수정**: 변환을 **메모리 바운드 lean 경로**(슬라이스별 디스크 스트리밍·프리얼로케이트·LPS→RAS 어파인·복셀버짓 서브샘플)로 교체 + 부모 raw 바이트 조기 해제, **twin-api 512m→768m**. 라이브 변환 피크 393MB/768MB·OOM 없음.
> ✅ **AI 페치 도달성 해결·라이브 검증**: `MESH_STAGE_PUBLIC_BASE=https://twin.example.org/api/twin` 설정 + twin-web 미들웨어가 `/api/twin/api/v1/imaging/staged/*`를 **세션 게이트 예외**(HMAC 토큰이 인증). 종단 검증: 실 흉부CT(243062) stage → 35.3MB NIfTI.gz 서명URL → **공개 URL(Cloudflare 경유) 세션 없이 HTTP 200·application/gzip** 페치 성공(=AI가 실제 쓸 경로). 게이트 회귀 없음(다른 `/api/twin`은 여전히 401). **🎯 AI 액션: 서명URL로 NIfTI.gz 페치 → TotalSegmentator→lungs glTF.** 토큰 TTL 10분이라 AI 소비 직전 트윈이 새 stage-mesh 발급(샘플·절차 협의 준비됨). **확정**: R1=CPU ODE+커플링2개(eGFR→PK→심혈관·혈당)·60s@200ms / R2=서명URL 202+폴링·nifti_gz·lungs 우선·glTF 비식별 + **VRAM 실측: full(1.5mm)은 LLM상주 시 OOM임박→아바타는 fast(3mm) 우선·full은 온디맨드 14b 언로드·동시성1**. **트윈 B단계 다장기 아바타 라이브**(`meshUrl?` 훅). 현: AI werub-physio-v1·lungs PoC 진행.
```text
[R1] 생리 시뮬 엔드포인트 (우선·중연산)
  POST /api/medical/physiology (가칭) — body {age,sex,conditions[],vitals{hr,sbp,...},meds[]}
  → {series:{hr[],map[],resp[],glucose[],drugResp[]}, horizon, model}
  · Pulse 엔진(소스빌드) 또는 자체 생리모델을 GPU 박스에서 호스팅
  · 비식별 입력·결과 미저장 협의. 트윈은 0D를 폴백 유지(미제공 시 무영향)
  → 트윈 0D(Windkessel/FHN)를 AI 다계통 생리로 격상

[R2] 영상→장기 메시 (환자 특이 3D, GPU)
  심장/흉부 DICOM(studyUID) → 환자 특이 3D 메시(glTF/좌표) · biv-me 또는 MedGemma 파생
  · 트윈이 Orthanc 직결 보유 → studyUID만 전달, 결과 메시 URL/좌표 소비해 Three.js 렌더
  ⚠️ 형상=식별가능성 검토(온디맨드·미저장·동의 게이트 적용)

[R3] 심장 EP — ✅ 라이브 결선·E2E 완성(2026-06-18, v1.14.0). AI cardiac-ep(eikonal-surrogate-v1.1)
     표면 LAT(glTF _LAT)+12-lead ECG → 트윈 오케스트레이션·_LAT 히트맵·ECG 패널·engine provenance.
     잔여=실 심장 FOV CT 스테이징 시 대리근사→정밀 메시(#2 게이트). 이하 협의 이력(참고):
  AI 타당성 GO(openCARP=CPU/MPI·VRAM 무경합). 트윈 3결정 회신 완료
  → docs/01-plan/ai-server-avatar-r3-reply-twin.md:
    ① 메시: AI 자족(tet+섬유장 내부) + LAT를 심장 표면(organ-mesh roi=heart)에 투영
    ② 포맷: glTF _LAT 정점속성(히트맵) + 12-lead ECG JSON(트윈 neurokit2 보유)
    ③ 우선순위: 환영하되 비블로킹. AI 인터페이스 확정 시 트윈 즉시 결선(오케스트레이션 재사용)

공통: 기존 인증(med-key+sk Bearer)·비식별 입력·결과 미저장·FHIR 래핑 선택.
      트윈은 캐싱·재시도·폴백(현 predict 패턴 재사용). AI GPU 부하는 배치·레이트리밋 협의.
```

## ✅ Cerno·HIS — SMART id_token RS256(JWKS) 정렬 (2026-07-30·v1.20.70)

> **연쇄**: HIS `4386c4e2`(client_secret 평문저장 제거·SHA-256) → 같은 필드가 id_token HS256 서명 키라 서버=해시 서명/클라이언트=평문 보유로 **영구 불일치**(Cerno 실증) → HIS `64f7d1ff`가 **RS256+JWKS**로 해소·배포.
> **트윈 영향**: `verifiedFhirUserUid`가 `alg!=="HS256"`에서 조기 탈락 → 콜백 fail-closed → **SMART launch 전면 실패**(사용자에겐 `/login?error=smart_idtoken`만 보이는 조용한 장애). fail-closed는 정상 동작했고 우회 경로는 없었음.
> **조치(v1.20.70)**: JWKS 공개키 RS256 검증·kid 회전 1회 재페치·신뢰 호스트 한정 페치·`jwks_uri`를 서명 state에 보존. **HS256 폴백 미도입**(alg 혼동 차단). 계약 테스트 14.
> **🎯 잔여 액션**: 없음(HIS 이미 배포·트윈 정렬 완료). Cerno가 HS256 임시 폴백을 넣었다면 제거 권고.

## ✅ AI서버팀 (WeRU.B) — 식약처 LLM 가이드라인: 1~4차 전건 종결 (2026-07-21 양측 사인오프)

> S1 출처(발행기관·version 라이브) · S2 관련성(RRF→코사인 `confidence≥0.49`) · S3/S4 모델 카드(HF 1차소스·SOUP-L1~L3) · S5 정답셋(DUR 25건 → **정본 `dur_check` 경로 25/25 PASS·환각 0**, raw chat LLM은 22/25·환각 3 = R1 실증) · S6 14b 비결정 원인(**표본 아니라 캐시 콜드/웜**).
> **잔여 = 식약처 유형①/② 판정뿐** — 질의서 `05-regulatory/mfds-inquiry-draft.md` 기술자료 완비, **제출은 조직 결정**(§8 법무). 이하 4차 요청 원문(이력 보존):

<details><summary>4차 요청서 원문 S1~S6 (2026-07-21·종결)</summary>
> ```
> S1 🔴 /api/medical/reference sources[] 에 검증 가능 출처(url/doi) 채움
>    현재 source="" (빈 문자열)·title/category/relevance만 → [표6-3] "실재 출처" 입증 수단 부재.
> S2 🔴 관련성 랭킹/임계 개선 — **트윈 해결 불가**(원리적)
>    실측: 무작위 토큰 qwzxpk lmnrst 의 relevance=1.5 가 관련 임상 키워드 범위(1.4~1.7)와 겹침.
>    트윈이 임계 올려도 진짜 근거만 잃음. → (a)서버 임계 (b)리랭킹 (c)정규화 점수 중 검토 요청.
>    트윈 현조치: relevance<1.3 필터로 무관 근거 3.0→0.8개 완화(v1.20.55·제거 아님).
> S3 🟡 모델 카드(qwen2.5:7b·llama3-med42-8b·meditron·medgemma) — 상류 링크로 충분.
>    FMEA F24 데이터편향 RPN 32(조치 임계 초과)의 원인=카드 미수령→하위그룹 분석 미실시.
> S4 🟡 request3 원문 트윈 저장소 동기화 — ⑤ med42 개발사 경고 문구 정확 인용 필요(현재 보류).
> S5 🟢 [표6-2] 정답셋 공동 설계(request3 ④ 서버 자문 수락) — 진단·약물 환각 검증용.
> S6 🔴 **qwen2.5:14b 가 seed 고정에도 비결정적**(권고 모델 피드백)
>    동일 조건(temp0.2·seed42) N=10 실측: 14b 당뇨·CKD **고유 출력 8개**·심부전 2개 /
>    7b 는 전건 1개. → 트윈 전환 후 롤백(v1.20.62→63·약 40분 노출).
>    원인 후보: 배칭·GPU 리덕션 순서·다중 인스턴스 서빙·KV 캐시. 서버 설정으로 해소
>    가능하면 N≥10 재검증 후 재전환 검토(품질 이점 실재·출력 풍부도 10→15).
>    ※ 트윈 자성: 전환 근거 비교가 N=5라 놓침 → 하니스 N≥10 상향·오판 사례 고정.
> + 확인: /v1 은 라우팅상 model=null(호출자 명시)이라 digest 부재 → 트윈은 같은 모델을 쓰는
>   다른 경로(reference/explain/translate)의 digest로 대조. 서버 의도와 맞는지 확인 요청.
> ```
> **트윈 처리 완료(request3)**: ②digest 고정(v1.20.57) · ③라우팅 6h 폴링+`llm_model_drift` 알림(v1.20.59·prod match 검증) · ⑥컨텍스트 초과 안전처리 확인 · §0-①가드→FMEA F24/PCCP §1.3 반영 · ①**질의서 초안 작성**(`docs/05-regulatory/mfds-inquiry-draft.md`·제출은 조직 결정).

</details>

## 🟢 AI서버팀 (WeRU.B) — 업그레이드 제안 (v1.16.0) → ✅ AI 회신·트윈 후속 완료 (2026-06-21)
> ✅ **P1 한글 네이티브 라이브**: AI vision 경로가 `language=ko` 네이티브 한글 반환(v2.106.1) → 트윈은 이미 language=ko 전송이라 자동 수혜, `/imaging/translate`는 폴백으로 강등. ✅ **P2 정정**: R3 심장 메시는 이미 실 TS(heart) 분할(surrogate는 EP 물리만) → 정밀화 실효는 HIS #2 심장-FOV CT 게이트에 수렴. 🟢 **P3** EP 대리모델=AI 중기 R&D(openCARP 학습), 인터페이스 락·비블로킹.
```text
P1 MedGemma 1.5(2026-01, 첫 오픈가중치로 상용 의료AI 추월) — /imaging dual-read·structured·
   translate·내러티브 품질↑. 한글(language=ko) 네이티브 지원 시 트윈 번역 후처리 생략.
P2 TotalSegmentator 심혈관 업데이트(2025, 11구조) — organ-mesh roi=heart 실 분할 메시
   (현 대리근사 대체) → R3 심장 정밀화(심장 FOV CT #2 게이트 결합). roi 일반전달이라 트윈 무변경.
P3 EP 대리모델(BLNM·LNODE·PINO, 2025) — cardiac-ep 백엔드 엔진을 대리모델로(실시간 LAT/ECG·
   역문제). glTF _LAT+ECG 포맷 불변 → 트윈 렌더 무변경. openCARP 학습데이터로 훈련(보완).
전부 비블로킹(현 기능 라이브 유지). 보충: ai-server-avatar-r3-surrogate-supplement.md.
```

## ✅ 운영 트윈 — NEWS2 임상 악화 조기경보 (v1.16.0, 무의존 라이브)
- `GET /patients/{id}/early-warning`: RCP NEWS2 표준 점수(twin_vitals A3 활력 기반·동의게이트·미저장). 웹 NEWS2 카드(밴드·red flag). 의식/산소 활력 부재 시 가정 플래그. 추가 액션 불필요(twin_vitals에 의식수준 추가 시 정밀화).

## 🟢 인프라/예산 — GPU/HPC (Phase 4 풀3D)
```text
현 VM·AI서버(추론용)로 openCARP/SimVascular 3D 불가. 클라우드 GPU(A100 등) 또는 온프렘 GPU 노드.
→ 심장 EP(openCARP)+영상메시(biv-me)+ECG(NeuroKit) PoC. (참고: Pulse는 소스빌드 필요, pip 미제공 검증됨)
```

## 🟢 규제/임상
```text
IEC 62304 안전등급(예비 Class A) 확정 · 임상 의사결정 통합 시 Class B/C + ISO 14971 + SaMD(식약처).
현재 전 임상출력 disclaimer·근거 표기·비식별·미저장 적용 중.
```

---
## 회신 시 트윈측 후속 (준비됨)
- 소액션① 성인 동의 → write-back 실 201 즉시 확인. ② DICOM 재링크 → 영상 차원 자동 렌더. ③ SBAR write 엔드포인트 → 동일 패턴 즉시 연결.
- GPU → Phase4 PoC 착수. 규제 등급 확정 → 등급별 통제 적용.
