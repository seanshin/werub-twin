# SCORE2 Asia-Pacific 현지화 — 구현 계획서

> 작성: 2026-06-21 · 상태: **P0 완료(스캐폴드·fail-safe)** · **P1 보류**(supplement 취득: 한국 스케일·남성 계수·남성 S0 확보 / 여성 계수·S0 검증출처 부재로 활성 불가 — §부록 A 판정) · **우선순위 하향**(K-CVD가 한국인 적합성 충족, SCORE2-AP는 부가) · 근거: [reference-survey-2026-06-21](../reference-survey-2026-06-21.md)
> 한 줄: SCORE2(2021)를 아시아·태평양 재보정한 SCORE2-AP(2025, 한국 NHIS 포함)를 다모델 패널(PCE·PREVENT·K-CVD·UKPDS)에 추가 — 한국+범아시아 교차검증.

## 1. 배경
- SCORE2-AP(Eur Heart J 2025;46(8):702): SCORE2 원계수 + 아시아·태평양 region 재보정 배수(한국 NHIS·Singapore·China·Brunei·Thailand). 연령 40–69·10년 치명+비치명 CVD. 입력=연령·성·흡연·SBP·총콜레스테롤·HDL(현 PCE 동일).
- K-CVD(개별 코호트)와 **상보적** — 다국가 East-Asia 재보정 관점.

## 2. P0 완료(2026-06-21, 무의존·스캐폴드)
- `risk/clinical_score2ap.py`: SCORE2 **공개 알고리즘 구조** 구현(변환변수·연령교호항·LP·baseline·2단계 region 보정). 계수 테이블(`_BETA`)·한국 스케일(`_AP_SCALES_KOREA`)은 **placeholder(빈값)** → fail-safe None.
- 2차 게이트 `_COEF_VERIFIED=False`(자동추출만으로 활성화 방지).
- `project()` 병기: `score2apCvd10yrPct`·`score2apAvailable`(미전사=None/False).
- 연령(40–69)·성별 불명·ln 정의역 가드. `test_score2ap.py`(fail-safe·2차게이트·더미계수 구조·단조성·게이트).

## 3. P1 게이트 — 전사 대상(계수 날조 금지)
활성화에 필요한 3종(K-CVD 패턴):
1. **SCORE2 2021 성별 β·S0(10)** — 원논문 Eur Heart J 2021;42:2439 Table S7, 또는 machine-readable(CRAN `RiskScorescvd`·`CVrisk` 등) 프로그램 추출. 변수집합: cage·smoking·csbp·ctchol·chdl + 연령 교호항 4종.
2. **Asia-Pacific region scale1/scale2 (한국)** — SCORE2-AP 2025 supplement. ⚠️ 2025 supplement 전용(machine-readable 소스 미발견) → K-CVD `.docx` 취득 방식(저널 직접 다운로드) 필요. 사람-액션 또는 supplement 취득 가능 시 결선.
3. **worked example(검증 벡터)** — 원저자 예시로 전사 정확성 자동 수용(PREVENT/K-CVD 패턴).

→ ①②③ 확보 후 `_BETA`·`_AP_SCALES_KOREA` 채우고 worked example 교차검증 통과 시 `_COEF_VERIFIED=True`.

## 4. 단위·구조 메모(확정)
- 콜레스테롤 mg/dL→mmol/L ×0.02586(PREVENT 동일). 변환: cage=(age−60)/5·csbp=(sbp−120)/20·ctchol=(tc_mmol−6)·chdl=(hdl_mmol−1.3)/0.5.
- 보정: risk = 1 − exp(−exp(scale1 + scale2·ln(−ln(1−uncal)))). (공개 구조 — 값은 게이트.)

## 5. 검증·거버넌스
- worked example 참조벡터 + 단조성·경계 불변식. 다모델 패널 검증수준 표기(거버넌스 §7) — SCORE2-AP는 P1 활성 시 "구현·인구적합" 수준(예후 자체검증은 별도).
- 계수 갱신은 [PCCP](../../05-regulatory/pccp-draft.md) C1·C2 적용.

## 부록 A — supplement 취득분 (2026-06-21, 공식 출처·검증/미검증 구분)
> 출처: SCORE2-AP supplement(`ehae609_supplementary_data.zip` → `Supplement_20240901.docx`), Europe PMC 경유 취득(Oxford CDN은 서명URL 차단·NCBI는 reCAPTCHA — Europe PMC `supplementaryFiles` API가 개방 제공). **계수 날조 금지** — 아래는 원문 전사값.

**① 한국 risk region = Low**(Supplementary Table 4: South Korea·Eastern Asia·연령표준화 CVD 사망 63.9 → Low risk region). 검증 코호트도 NHIS=Low.

**② Low region 재보정 스케일**(Supplementary Table 6, ✅ 정확 전사):
| | Male scale1 | Male scale2 | Female scale1 | Female scale2 |
|---|---|---|---|---|
| Low(한국) | −0.375229965 | 0.62020875 | −0.986572446 | 0.536743779 |

**③ SCORE2 core 계수 — 남성만**(Supplementary worked example "high risk region men", S0(10)=**0.9605**):
age 0.3742 · ctchol 0.1458 · chdl −0.2698 · csbp 0.2777 · diabetes 0.6457 · smoking 0.6012 · ctchol×age −0.0281 · chdl×age −0.0426 · csbp×age −0.0255 · diabetes×age −0.0983 · smoking×age −0.0755.
변환: cage=(age−60)/5 · ctchol=tc_mmol−6 · chdl=(hdl_mmol−1.3)/0.5 · csbp=(sbp−120)/20.

**잔여 게이트(활성 전 필수) — 2026-06-21 정밀조사 확정**:
1. 🔴 **여성 계수 + 여성 S0(10) 취득 불가(현 출처)** — AP supplement 전수 확인: baseline survival은 **남성 0.9605 1개만** 존재(여성 S0 없음, 0.986572446은 여성 *스케일*). 여성 계수 세트·여성 worked example 부재. 원 SCORE2 2021(Oxford EHJ, 접근 제한)·Europe PMC(전문 비개방·supplementaryFiles 빈값)·CRAN(래퍼만) 모두 양성별 계수 미확보. **K-CVD(개방 저널 .docx)와 달리 SCORE2는 검증 가능한 여성 계수 소스 없음.**
2. ⚠️ **worked example 재현 불일치 + 모델 구조 의문** — 예제 LP=−0.826(표기 −0.77706, 최종 1.8%만 일치). 게다가 예제가 **당뇨 계수(0.6457) 포함** = 표준 SCORE2(당뇨 제외, SCORE2-Diabetes 별도)와 불일치 → 예제 모델이 비표준일 가능성. 개인(binary) 검증벡터·구조 확정 불가.

**판정: 현 출처로는 활성 불가(보류).** 추측 여성 계수·미검증 활성화는 환자안전 위반(계수 날조 금지). **우선순위 하향** — 한국인 적합성은 이미 **K-CVD(라이브·검증)**가 충족하므로 SCORE2-AP는 *범아시아 교차검증용 부가 모델*. 결선 조건: ① ESC 공식 SCORE2 자료 또는 기관 접근으로 **양성별 계수+S0** 확보 ② 개인 worked example 정확 재현 ③ 당뇨 포함 여부 구조 확정. 확보 시 `_BETA`(남+여)·`_AP_SCALES_KOREA`(이미 확보) 채우고 검증 후 `_COEF_VERIFIED=True`. 현재 fail-safe 유지(엔진 None). 계수 갱신 거버넌스=[PCCP](../../05-regulatory/pccp-draft.md) C1.

## 출처
[reference-survey-2026-06-21](../reference-survey-2026-06-21.md) · SCORE2-AP [Eur Heart J 2025;46(8):702, supplement] · SCORE2 [Eur Heart J 2021;42:2439].
