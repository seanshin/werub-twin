# 임상 입력 소싱 검토 — 신규 위험 점수(v1.20.10~20) 입력 항목

> 작성 2026-07-13. 배경: 신규 위험 점수 카드(AF·입원·간·폐렴·PE/DVT·Caprini)가 **자동감지 baseline만
> 표시**하고 임상 입력 항목은 미완성. "입력 컨트롤을 트윈 카드에 추가"하기 전에 **입력을 트윈이 캡처하는 게
> 맞는지 vs HIS에서 소싱/요청받아야 하는지** 먼저 결정한다.

## 1. 아키텍처 원칙 (결론 선행)

트윈은 **분리형 소비자**다(ADR-001). PHI는 HIS가 원천이고, 트윈은 파생만 저장(온디맨드·미저장·감사).
현재 소비 FHIR = Condition·Observation·MedicationRequest·AllergyIntolerance·Encounter. **Procedure·Device 미소비.**

→ **트윈에 임상 데이터 입력 UI를 만드는 것은 기본 아키텍처에 반한다:**
1. **그림자 기록**: 트윈에 입력된 임상 소견이 EMR에 없으면 문서 분절 → 원천 불일치.
2. **소비자 원칙 위반**: 임상 문서화 지점은 HIS, 트윈은 오케스트레이션/파생.
3. **SaMD 규제**: 결정지원 도구에 입력된 임상 평가가 EMR과 분리되면 문서·감사 우려.

→ **올바른 순서**: ① 각 입력을 FHIR 리소스로 분류 → ② HIS 소싱 가능한 것은 게이트 요청(#7/#8 패턴) →
③ 트윈 plug-and-play 소비(사전배선) → ④ **진성 임상 게슈탈트 잔여만** 트윈 override(전이·비저장·what-if).

## 2. 입력 항목 분류 매트릭스

범례: **A**=Observation(트윈 소비중·HIS 노출/트윈 추출) · **B**=Procedure(**미소비**·게이트+소비 신설) ·
**C**=Condition+등급(소비중·등급 파싱) · **D**=간호 플로우시트/Encounter · **E**=진성 게슈탈트(비구조·override 정당).

| 점수 | 입력 항목 | 소싱 경로 | FHIR 표준 | HIS 액션 |
|---|---|---|---|---|
| Caprini | 수술 유형(소/대/관절경/복강경)·최근 대수술 | **B** | Procedure(code·performed) | 신규 노출 + 트윈 Procedure 소비 |
| Caprini | 선택적 관절치환·고관절/골반/다리 골절수술 | **B** | Procedure(SNOMED 수술코드) | 상동 |
| Caprini | 중심정맥관 | **B** | Procedure/Device | 상동 |
| Caprini | 혈전성향 패널(Factor V Leiden·프로트롬빈20210A·루푸스항응고·항카디오리핀·호모시스테인·HIT) | **A** | Observation(LOINC 유전/응고) | HIS 노출 시 트윈 추출(ACR 패턴) |
| Caprini | 임신/산욕·경구피임/HRT | **A/C** | Condition/MedicationRequest | 일부 소비중(meds)·확장 |
| Caprini | 석고고정·72h+ 와상·내과 와상 | **D** | Observation(mobility)/Encounter | 간호 문서 노출 요청 |
| CURB-65 | 착란(신경증상) | **A/C** | Observation(GCS/정신상태)·Condition(급성 착란) | 정신상태/GCS 노출 요청 |
| Child-Pugh | 복수 등급(none/slight/moderate) | **C** | Condition(R18.x)+severity·영상 소견 | 등급 코딩/파싱 |
| Child-Pugh | 간성뇌증 등급(none/1–2/3–4) | **C** | Condition(K72.x)+grade | 등급 코딩/파싱 |
| Wells PE | 부동/최근 수술(≤4주) | **B/D** | Procedure·Encounter | Procedure 소비(공유) |
| Wells PE | 객혈 | **A/C** | Observation(증상)/Condition | 노출 시 소비 |
| Wells PE | **PE가 최우선 진단(동등 이상)** | **E** | 없음(임상 게슈탈트) | 트윈 override(전이·비저장) |
| Wells DVT | 압통·다리부종·종아리 >3cm·함요부종·측부정맥 | **D/E** | Observation(신체진찰)—대개 비구조 | 진찰 문서 노출 or override |
| Wells DVT | **대체진단 동등 이상 유력** | **E** | 없음(임상 게슈탈트) | 트윈 override(전이·비저장) |

**이미 자동감지 결선**(무액션): 나이·성별·SBP/DBP·HR·BMI·크레아티닌/빌리루빈/알부민/INR·문제목록
(악성종양·과거 VTE/DVT·CHF·COPD·폐렴·MI·뇌졸중·IBD·정맥류·당뇨·HTN 등)·흡연·eGFR.

## 3. HIS 게이트 요청 (HANDOFF 등재 예정)

우선순위 순(트윈 사전배선 후 plug-and-play):

**[HIS 요청 #9] Procedure 리소스 노출** — 최대 언락(Caprini 다수·Wells PE 수술/부동).
`GET /Procedure?subject=Patient/{id}` (FHIR R4): code(SNOMED/CPT 수술유형)·performedDateTime(최근성)·
category(major/minor·arthroscopic/laparoscopic 구분 가능하면). 중심정맥관은 Procedure 또는 Device.
→ 트윈: Procedure 소비 신설 → 수술유형·관절치환·골절수술·중심정맥관 자동감지(Caprini 2/5점·Wells 1.5점).

**[HIS 요청 #10] 혈전성향 검사 패널 노출** — Observation(LOINC): Factor V Leiden(진단), 프로트롬빈
G20210A, 루푸스항응고인자, 항카디오리핀 항체, 호모시스테인, HIT 항체/기능검사.
→ 트윈: `_obs_value` 추출 사전배선(ACR/흡연 패턴) → Caprini 3점 인자 자동.

**[HIS 요청 #11] 정신상태/GCS·복수/간성뇌증 등급 코딩** — ① 정신상태(급성 착란/섬망) Observation
(GCS 총점 LOINC 9269-2 또는 정신상태 코드)·Condition(급성 착란 R41.0) → CURB-65 착란 + AWOL 정밀화.
② 복수·간성뇌증 Condition에 severity/grade 코딩(또는 전용 Observation) → Child-Pugh C/E 등급 자동.

**[HIS 요청 #12·선택] 간호 이동성 플래그** — 와상(≥72h)·석고고정·이동 제한을 Observation/Encounter로 노출
→ Caprini/Wells 부동 인자 자동. (간호 문서 구조화 필요 — 후순위.)

## 4. 트윈측 즉시 가능(무-HIS·사전배선)

게이트 개방 전이라도 **소비중 리소스에서 추출 가능한 것**은 지금 사전배선(입력 도래 시 자동):
- Condition **등급 파싱**: 복수(R18)·간성뇌증(K72)·착란(R41) 코드 감지 → 등급 미상 시 "있음=경증(2)" 보수적
  가정 대신 **감지만 표면화**(등급은 여전히 임상 확인). *fail-safe: 등급 불명 → override 필요 표기.*
- Observation **혈전성향/호모시스테인/GCS 추출 사전배선**(HIS가 이미 노출한 경우 즉시 소비).
- 자동감지 결과에 **"자동 소싱 vs 임상 입력 필요" 구분 표면화**(현재 missingInputs/unknownFactors 확장).

## 5. 트윈 override의 정당 범위 (E만)

트윈 카드/엔드포인트 override는 **진성 임상 게슈탈트(E)**에만 한정한다:
- Wells PE "PE 최우선 진단", Wells DVT "대체진단 동등 이상", (구조화 안 된) 신체진찰 소견 일부.
- **전이·비저장·what-if**로 프레이밍(트윈 non-storage 원칙·감사 유지). **문서화 아님** — EMR 기록은 HIS write-back.
- 즉 "입력 컨트롤"은 만들되 **최소·전이·게슈탈트 한정**이며, 구조화 가능한 나머지는 HIS 소싱이 정본.

## 6. 결론 · 순서

1. **입력 UI 전면 신설은 보류**(아키텍처 위반). 
2. **HIS 게이트 요청 #9~#12 발행**(Procedure=최우선) — HANDOFF 등재.
3. **트윈 사전배선**(Condition 등급·Observation 혈전성향/GCS 추출·소싱구분 표면화) — 무-HIS 즉시.
4. 게이트 개방 시 자동감지 확장(plug-and-play).
5. **최소 override UI**는 게슈탈트(E) 한정으로만(전이·비저장) — 별도 결정.

교훈: 신규 점수의 "미완성"은 UI 부재가 아니라 **임상 입력의 원천(HIS) 미배선**이다. 트윈 입력 UI로 메우면
그림자 기록이 된다 — #7/#8처럼 HIS 노출 → 트윈 소비가 정본 경로.
