# Feature Plan: Pulse 예후 What-if (pulse-forecast)

> PDCA Plan · 2026-06-27 · Pulse POC(조건부 채택, [pulse-physiology-poc](../pulse-physiology-poc-2026-06.md)) 후속 통합. SOUP-18.

## 1. 목적·배경
Pulse 생리엔진을 트윈의 실제 기능 — **비동기 기전 악화예측·치료 What-if** — 으로 배선해 NEWS2를 *반응형 시점 점수*에서 *예측형 조기경보*로 격상한다. POC §7.4가 본체 통합을 별도 plan으로 분리했고 본 문서가 그것이다.

**v1 범위(확정)**: 비동기 잡+폴링 · 시나리오 3종 · 관리자 전용 · **전형환자 What-if**(인구통계 대표 state — 환자별 정밀은 실데이터 캘리브 게이트, FMEA F16) · **flag off 기본**(무회귀).

## 2. 설계 (구현 완료)

### 2.1 pulse-poc 서비스 확장 (`services/pulse-poc/app.py`, image 0.3)
액션 디스패치 일반화 + 시간차 `at_s`. 3 개입(VM 물리 검증 완료):
- `hemorrhage`(SEHemorrhage) — 점진 악화(HR↑·BV↓·저혈압).
- `fluid`(SESubstanceCompoundInfusion·Saline·rate·bag) — 수액소생.
- `pneumonia`(SEPneumoniaExacerbation·양폐 severity) — 감염성 호흡 악화(SpO₂↓↓). **※ Pulse 4.3.1엔 sepsis 직접 액션 부재 → 폐렴악화로 대체**(정직 라벨).

### 2.2 트윈 (worker 한정 소비 — API 무의존)
- `twin/config.py`: `pulse_base_url`(기본 `http://pulse-poc:8300`)·`pulse_enabled=False`·`pulse_max_horizon_s=1800`(F19 상한).
- `twin/clients/pulse.py`(신규): `PulseClient` — httpx + 서킷브레이커(`breaker("pulse")`/`CircuitOpen`), `simulate()`·`health()`.
- `twin/routers/kpi.py`: `POST /api/v1/kpi/pulse-forecast`(admin·202·flag off→503·시나리오/프로필 검증·horizon 상한) → `SimJob(scenario_type="pulse_forecast")` enqueue(`sim_queue_key`). `GET /api/v1/kpi/pulse-forecast/{job_id}`(admin·폴링).
- `twin/worker.py`: `_process_job`에 `pulse_forecast` 분기 — `PulseClient().simulate()` → 각 vitals를 `news2_score`에 통과 → `news2Trajectory`(t_s·news2·band·redFlag) + disclaimer.

### 2.3 재사용(신규 코드 최소화·마이그레이션 0)
`SimJob`+`sim_queue_key`+`_process_job`(잡 인프라)·`require_admin`·`get_redis`·`news2_score`·`circuit`·`{data,meta}` 규약.

### 2.4 시나리오→개입 매핑(`_pulse_actions`)
- hemorrhage → `[hemorrhage(sev)@0]`
- pneumonia → `[pneumonia(sev)@0]`
- fluid_resuscitation → `[hemorrhage(sev)@0, fluid(Saline,300mL/min,1000mL)@horizon/3]` (악화→회복 What-if)
- profile: adult_male→StandardMale · adult_female→DefaultFemale

## 3. 거버넌스·안전
- **Class A**: 조언적·인간최종·진단 아님. 모든 result에 disclaimer("전형환자 기전 What-if·환자별 정밀 아님·…").
- **신뢰경계**: worker만 내부 DNS `pulse-poc:8300` 호출(twin-net). 트윈 API 외부표면 무추가. pulse-poc 외부 미노출(127.0.0.1·`test_compose_isolation`).
- **PHI**: 전형환자(인구통계만)=PHI 아님. Pulse 무상태·로그 비활성.
- **체온**: Pulse vitals 미요청 → NEWS2 temp=37 정상 가정(subscore 0). 후속서 SkinTemperature 요청 검토.

## 4. 검증 (완료/잔여)
- ✅ **pulse-poc 3 시나리오 HTTP 스모크**(VM): 출혈 악화·수액소생 V자회복(BV 4893→5321)·폐렴 SpO₂ 97→83%.
- ✅ **단위/통합**(`pytest`, 593 passed): client(payload·서킷)·엔드포인트(503/403/422/202/404/horizon상한)·worker(mock Pulse→news2Trajectory 밴드 상승).
- ✅ **무회귀·ruff** 게이트.
- 🟡 **프로덕션 E2E**(잔여): twin 배포 + `PULSE_ENABLED=true`·`--profile pulse` → 실 `POST /kpi/pulse-forecast` 폴링으로 NEWS2 low→medium 확인.

## 5. 배포 (gated)
flag off 기본 → 미설정 시 503(무영향). 사용 시 ops가 `--profile pulse` 기동 + `PULSE_ENABLED=true`. 채택 잔여 게이트(POC §7.4): 실데이터 캘리브 검증(환자별 정밀 승격).

## 6. 변경 파일
- 신규: `twin/clients/pulse.py`, `tests/test_pulse_client.py`, `tests/test_pulse_forecast.py`, 본 문서.
- 수정: `services/pulse-poc/app.py`(0.3)·`docker-compose.yml`(image 0.3)·`twin/config.py`·`twin/routers/kpi.py`·`twin/worker.py`.
- 마이그레이션: 없음(SimJob 재사용).
