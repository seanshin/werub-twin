# Myokit 0D 심장 활동전위 고도화 — Luo-Rudy 1991 이온 모델 (2026-07-06)

> `sim/organ.py`의 toy FitzHugh-Nagumo(위상학적) 심장 AP를 **검증된 이온 전류 모델**로 격상.
> 결론: **오프라인 Myokit 검증 소스 → numpy 이식**(런타임 의존 0)으로 결선·라이브(v1.20.8).

## 배경·동기
- 기존 `cardiac_action_potential`은 이온 기반이 아닌 **ERP 파라미터 + 지수 감쇠 파형**(정규화 −1~+2). 불응기가 하드코딩(`erp=0.30`)이라 rate-dependence를 흉내낼 뿐, 실제 AP 형태·이온 동역학·APD restitution 부재.
- 확장 검토(2026-07-06)에서 "채택·미구현" 항목으로 식별. Myokit(검증된 CellML 이온 모델 라이브러리)로 격상 가치 재평가.

## S0 타당성(실측)
- `pip install myokit`(1.39.2) 성공. `lr-1991.mmt`(Livshitz-Rudy, 8상태) 로드·읽기 가능한 검증 방정식 확보.
- **Myokit 네이티브 `Simulation`은 Sundials/CVODES C 컴파일 필요 → macOS 로컬 실패**(clang), 컨테이너 런타임 편입 시 15GB VM 부담·빌드툴 유입. → **런타임 Myokit 부적합** 확정.
- Myokit `python` 익스포터는 **순수 Python(math·Sundials 무관)** 코드 생성 → 오프라인 검증 소스로 활용 가능.
- **판정: 오프라인 Myokit로 검증 방정식 확보 → numpy 이식**(프로젝트의 경량 자립 패턴 정합). Myokit은 런타임 의존 아님(requirements 미추가).

## 구현
- `sim/cardiac_lr1.py` — LR1 8상태(V·INa[m,h,j]·ICa[d,f,Ca_i]·IK[x]) numpy 이식. 방정식은 `lr-1991.mmt` 정합 전사.
- 적분: **게이트 = Rush-Larsen**(해석적 지수, 강성 무조건 안정) · V·Ca = forward-Euler. dt=0.02ms(정확·안정, 4박동 ~0.8s).
- `organ.py::cardiac_action_potential`을 LR1 위임으로 교체 — **출력 계약 보존**(capture_ratio·spikes·stimuli·erp_s·waveform·params) + 생리 필드 추가(apd90_ms·v_rest_mv·v_peak_mv·dvdt_max_mv_ms·model_ref).
- capture = 박동이 전파 임계(peak>+10mV) 달성 여부 — 빠른 페이싱 시 진폭붕괴로 자연 발생(하드코딩 ERP 아님). erp_s ≈ APD90(막회복 근사).
- 표시 파형: 피크 보존 다운샘플(날카로운 upstroke +48mV가 aliasing으로 잘리지 않게).

## 검증
| 지표 | 이식(numpy) | LR1 문헌/Myokit | 판정 |
|---|---|---|---|
| V_rest | −84.4 mV | −84.5286(초기조건)·Myokit 익스포트 −84.40 정확 일치 | ✅ |
| V_peak | +48 mV | ~+40~50 mV | ✅ |
| APD90(1Hz) | 379 ms | ~360~380 ms | ✅ |
| dVdt_max | 376 mV/ms | ~300~400 mV/ms | ✅ |
| APD restitution | 379→333→286 ms (율↑) | 단조 단축 | ✅ |
| rate-dependent 캡처손실 | BCL 350ms → 3/6(교대맥/차단) | 창발 부정맥 기질 | ✅ |

- 회귀 테스트: `test_cardiac_lr1.py`(문헌값·restitution·캡처손실·피크보존) + `test_organ.py` 갱신(이온 지표·restitution). 672 passed·ruff clean.
- 정지전위가 Myokit 익스포트와 **정확 일치**(−84.40) → 이식 정확성 강한 근거(날조 금지 준수).

## 후속: 임상 신호 연결 (v1.20.9)
- LR1 창발 신호를 임상 가치로 레버리지: **`ep_stability(hr)`** — 환자 HR로 캘리브해 부정맥 취약 밴드(안정/주의/취약)를 `/organ/ward·icu`→VitalsTab에 노출. 견고한 신호(캡처손실·확장기간격·정상상태 교대맥)만 사용, restitution 기울기는 수치 불안정(2율 근사)이라 band 미사용(S1-S2 프로토콜 게이트).
- **ICU 코호트 성능 회귀 수정**: v1.20.8이 코호트 루프에 환자당 full 이온 sim을 유발 → 경량 파라미터(dt=0.06·beats=4)로 완화.

## TT06(인간 모델) 조사 결과 — 취득 성공·이식 보류 (2026-07-06)
> **결론: 심장 이온 트랙은 LR1로 종결**(사용자 결정). TT06은 취득 가능하나 검증 이식이 불균형하게 무거워 보류.

- **모델 취득 ✅**: Chaste 저장소 `heart/src/odes/cellml/TenTusscher2006Epi.cellml`(검증 epi·19상태) raw 다운로드 → Myokit CellML 임포트 성공(V·Xr1/Xr2/Xs·m/h/j·d/f/f2/fCass·s/r·Ca_i/Ca_SR/Ca_ss·R_prime·Na_i·K_i). 내장 시간기반 자극(i_Stim·period 1000·amp −52). *Physiome는 서버 500·git-workspace로 막혔으나 Chaste가 대체 검증소스.*
- **참조 검증 경로 ✅**: `model.evaluate_derivatives(state, inputs={'time':t})` 순수 Python 동작(Sundials 불요·init V −85.23 정합) → 원리상 오프라인 참조 생성 가능.
- **이식 블로커 🔴**(3중 마찰): ①forward-Euler는 19상태 stiff서 발산(V→−5167mV) ②scipy LSODA는 Myokit RHS 호출 오버헤드로 2분+ ③Myokit Python auto-export가 이 CellML서 스코핑 버그(`Engine.K_o`)로 실행 실패. → 안정 참조·numpy 이식에 상당 추가작업(12게이트 g_inf/tau 추출→Rush-Larsen) 필요, 교육용 0D 증분 대비 불균형.
- **미래 재개 경로**(게이트 아님·투자 결정): TT06 게이트는 대부분 dg/dt=(g_inf−g)/tau 형식 → Rush-Larsen 직접 적용 가능. Chaste CellML + `evaluate_derivatives`(소구간 고정dt) 참조로 검증. LR1 패턴 재사용.

## 잔여(외부 게이트)
- **O'Hara-Rudy 2011**(41상태·더 큼): TT06보다 무거움.
- **조직 전도·환자 특이 3D EP**: openCARP/MonoAlg3D GPU 트랙([[project-expansion-candidates]]).
- **조직 전도·환자 특이 3D EP**: 단세포 0D 한계 — openCARP/MonoAlg3D GPU 트랙(외부 게이트, [[project-expansion-candidates]]).
- 성능: 순수 Python ~0.8s/4박동. 대량 호출 시 numba/벡터화 여지(현 PoC엔 불요).
