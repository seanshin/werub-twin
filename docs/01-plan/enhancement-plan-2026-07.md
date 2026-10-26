# 보완 계획서 — 진행 가능(무 외부게이트) 완결성 하드닝

> 작성 2026-07-14 (v1.20.35 기준·751 passed). 목적: **외부 게이트(실데이터·HIS 데이터모델·AI/GPU·규제 실행)
> 없이 지금 착수 가능한** 보완 작업을 우선순위로 정리. 신규 임상 확장(무의존)은 ~99% 소진 →
> 남은 가치는 **이미 구축한 것의 갭 메우기(완결성)**. 정합: [[project-status]] · [[project-coverage-backlog]] ·
> `clinical-algorithm-spec.md` · [[project-expansion-candidates]].

## 원칙

- **완결성 > 신규**: 화면에 표시되는데 근거 추적이 안 되는 수치, 커버리지 사각, 문서 미등재를 우선 닫는다.
- **무 외부게이트만**: 실데이터·HIS 신규 필드·AI 후속·인증 실행이 필요한 항목은 §대기로 분리(재제안 금지).
- **PHI 캐싱 금지·계수 날조 금지** 유지. 근거는 전부 `clinical-algorithm-spec.md` 정본에서 전사.

---

## A. 근거 추적 완결 (최우선 · 사용자 지속 요구) ★

**갭**: 위험 카드 7종은 `ⓘ 근거·계산식·출처` 완비(라이브 검증됨). 그러나 **RiskTab 상단 CVD/신장/조기경보
영역과 헤더 종합지수**의 수치는 `riskEvidence.ts` 카탈로그에 **항목이 없어 토글이 붙지 않는다**. = 각 수치 근거
추적 원칙의 사각.

| # | 미추적 수치 | 노출 위치 | 출처(정본 전사) | 공수 |
|---|---|---|---|---|
| A1 | **ASCVD 다모델** PCE·K-CVD·PREVENT·SCORE2-AP·UKPDS | RiskTab 다모델 비교 | PCE=ACC/AHA 2013·K-CVD=e-epih 2022·PREVENT=AHA 2023·SCORE2-AP=범아시아·UKPDS | 0.5일 |
| A2 | **eGFR(CKD-EPI 2021)** + KDIGO CKD 범주 | RiskTab·인사이트레일·헤더 | CKD-EPI 2021 인종배제·KDIGO 2012 heat map | 0.3일 |
| A3 | **NEWS2** | RiskTab·VitalsTab·요약 | RCP NEWS2 2017 | 0.2일 |
| A4 | **종합 위험지수**(예: 0.292) 산식·가중·밴드 | 헤더·핵심지표·HIS 임베드 | 트윈 자체 합성지수 — **가중식·구성요소를 명시 노출**(파생 투명성) | 0.3일 |

**작업**: `riskEvidence.ts`에 A1~A4 항목 추가(formula·interp·source·worked) → `docs/02-design/clinical-algorithm-spec.md`에
동기(정본) → **RiskTab 상단 CVD/신장/조기경보 섹션 + 헤더 종합지수에 `EvidenceDetails` 배선**. vitest로
카탈로그 완결성(표시 키 ⊆ 카탈로그 키) 테스트 추가 → **회귀 방지: "표시되는데 근거 없는 수치" 0 보장**.

> A4 주의: 종합 위험지수는 공표 점수가 아닌 **트윈 합성치**다. 계수 날조가 아니라 *우리 정의를 투명 노출*하는
> 것 — "가중 평균(구성·가중·정규화 방식)"을 그대로 기술하고 "참고용·비진단·비공표점수"를 명시.

## B. 커버리지 하드닝 (지속 백로그)

**현**: 751 passed. 신규 모듈은 테스트 있음(liver·pneumonia·wells·inpatient·pulse_calibrate). 잔여 사각:

- **B1**: `patients.py` 신규 SMART 소비 경로(`_his_childpugh`·`_his_consciousness`·`_his_recent_surgery`·
  `_his_central_line`·조건 자동감지) — 정상/누락/시스템분리 파싱 단위 테스트. **양 ROI**(프로덕션 E2E서
  Child-Pugh system-split 버그가 실제 발생했던 영역).
- **B2**: 오염 방지 헬퍼(`_serum_cr_obs`·`_name_matches`·`_ANALYTE_EXCLUDE`) 경계 테스트 보강(요/혈청 Cr·
  Non-HDL·ACR·직접빌리루빈 등 회귀 고정).
- **B3**: 프런트 카드 `bandKey`/밴드 정규화(`riskBand.ts`)·`limitedFetch` 동시성 상한 vitest 확장.
- 저 ROI 유지(재제안 금지): imaging_stage(nibabel)·worker·SSE — 고비용 의존.

## C. 문서·거버넌스 등재

- **C1**: SBOM/SOUP 갱신 — 세션 중 추가 의존(`fhir.resources 8.3.0` 등) 반영 여부 점검·CycloneDX 재생성.
- **C2**: V&V·model_registry에 **신규 위험 클래스**(liver FIB-4/APRI/MELD-Na/MELD3/Child-Pugh·pneumonia CURB-65·
  wells PE/DVT·Caprini) + **pulse_calibrate P0** 검증수준·테스트 매핑 등재. FMEA에 신규 고장모드(오염·SMART 파싱)
  이미 일부 반영됐는지 확인·보완.
- **C3**: `/manual` 위험모델 해설표에 세션 신규 점수(liver·pneumonia·PE·DVT·Caprini·MELD3) 행 추가 정합.

## D. UX·신뢰성 잔여 (선택)

- **D1**: body-map 위험 내비 **Phase 3 잔여** — 측정 시각 배지는 Child-Pugh만 적용됨(v1.20.33). 다른 HIS
  계산값(있으면)으로 확장·존별 밴드 집계 정확성 시각 검증(브라우저).
- **D2**: 입력 가용성 메시지 일관화 — "입력 부족(X) → Y 불가", "⚠️ HIS 데이터모델 대기"가 카드마다 문구
  상이. 공통 컴포넌트로 통일(근거 추적의 일부).
- **D3**(관찰): 백엔드 요청스코프 dedup — 현재 `limitedFetch`(브라우저 상한)+429 백오프로 충분 판정([[project-perf-learnings]]).
  실사용 부하서 잔여 429 관측되면 재개(그 전엔 미착수).

---

## 권장 실행 순서

1. **A(근거 추적 완결)** — 사용자 최우선 관심·무의존·즉시 가치. A1→A4 + 완결성 회귀 테스트.
2. **C2/C3(거버넌스 등재)** — A와 같이 정본 동기화되므로 인접 작업.
3. **B(커버리지)** — B1 우선(실버그 이력 영역).
4. **D** — 선택·브라우저 검증 동반.

각 항목은 독립 릴리즈 가능(작은 배치). A는 1회 릴리즈로 A1~A4 묶음 권장.

## 대기 (외부 게이트 · 착수 불가 · 참고)

- **실데이터 전환**([[project-realdata-transition]]): Pulse P1 캘리브 검증·예후 백테스트 실측·DEMO_LAB 제거·동의·DB백업.
- **HIS 데이터모델**([[project-his-gates]]): Caprini 석고/응고인자·#10/#12 잔여 필드 → HIS 추가 시 소비.
- **AI/GPU**: R3 후속·EP 대리모델·MedGemma 후속.
- **규제 실행**: Class 등급·인증 심사·IRB(검증 코호트) — 조직/예산 게이트.

---

## 상태 감사 (2026-08-26 · v1.20.79 시점)

작성 후 7주간의 릴리즈를 코드와 대조해 **실제 잔여**를 가렸다(완료된 것을 재제안하지 않기 위함).

| 항목 | 상태 | 근거 |
|---|---|---|
| **A1~A4 근거 추적** | ✅ 완료 | v1.20.36~37에서 CVD 다모델·eGFR·NEWS2·종합지수 배선, **v1.20.74에서 전면 세밀화**(변수·밴드·적용·논문 링크 `refs`) |
| **B1 SMART 소비 경로 테스트** | ✅ 완료 | `test_patients_clinical.py`·`test_smart_fhir.py`가 `_his_childpugh`·`_his_consciousness`·`_his_recent_surgery`·`_his_central_line` 커버 |
| **B2 오염 방지 경계** | ✅ **본 릴리즈 완료** | `tests/test_analyte_matching.py` 신설(단어경계 6종·배제 맵 4클래스·`_obs_value` 우선순위·혈청 Cr 필터) |
| **B3 프런트 vitest** | ✅ 완료 | `riskBand`·`limitedFetch`·카드 테스트 존재(vitest 79) |
| **C1 SBOM/SOUP** | ✅ **본 릴리즈 완료** | `fhir_core==1.1.10`이 requirements 직접 핀인데 **cyclonedx.json에 누락**되어 있던 것 발견·등재(19→20 컴포넌트), md 개수·범위 문구 정합 |
| **C2 model_registry/V&V 등재** | ✅ 완료 | 공표 점수는 `_COEF_VERIFIED` 게이트 비대상(거버넌스 §1 명시)·[model-catalog](../02-design/model-catalog.md)가 전 모델 인덱스로 CI 강제(v1.20.73) |
| **C3 매뉴얼 해설표** | ✅ **본 릴리즈 완료** | liver·pneumonia·VTE 행은 기존 존재, **PE 중증도(PESI·sPESI·A–E) 행 누락** 발견·추가 |
| **D1 측정 시각 배지 확장** | ⏸ 보류 | HIS 계산값이 Child-Pugh 외 없음 — 확장 대상 부재(HIS 게이트) |
| **D2 입력 가용성 메시지 통일** | ✅ 완료 | v1.20.39~41 `CardNote`(Loading/Unavailable/ConsentRequired/MissingInputs/AutoDetected) + v1.20.75 `CardError` |
| **D3 백엔드 요청스코프 dedup** | ✅ 완료(판정 역전) | 당시 "충분 판정·미착수"였으나 **P0 실측(차트 39콜)이 근거를 뒤집어** v1.20.77~78에서 `request_memo`+번들로 구현(30→7콜) — [perf-ux-enhancement §8](features/perf-ux-enhancement.plan.md) |

**결론: 본 계획서의 무의존 항목은 D1(HIS 게이트) 제외 전부 종결.** 후속 완결성 작업은
[perf-ux-enhancement.plan](features/perf-ux-enhancement.plan.md)과 [coverage backlog](coverage-hardening-backlog.md)로 이관.

---
*본 계획은 무 외부게이트 완결성 작업만 담는다. 신규 임상 확장은 소진 상태이며, 가치는 "이미 보이는 것을
끝까지 추적·검증·문서화"하는 데 있다. 대기 항목은 게이트 개방 시 즉시 착수한다.*
