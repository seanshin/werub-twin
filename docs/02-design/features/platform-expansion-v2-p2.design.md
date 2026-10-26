# Design: 플랫폼 확장 v2 — P2 (X4 알림 라우팅 · X5 운영 브리핑 · X6 시뮬 시나리오)

> PDCA: Design / 작성: 2026-06-10 · Plan: [platform-expansion-v2](../../01-plan/features/platform-expansion-v2.plan.md) §3 P2 · OSS: [oss-survey](../../01-plan/reference-oss-survey-2026-06.md)
> 선행: P1(X1~X3) 라이브([P1 설계](platform-expansion-v2.design.md)·[보고서](../../04-report/platform-expansion-v2.report.md)). 본 설계는 P1 알림/워커/시뮬 토대를 재사용.
> 불변식: 무영향 · 비PHI(집계만) · 검증 우선 · 단일 VM 15GB·GPU없음·Python3.12 · CI green.

## 0. 공통 기반 (P1 실측 재사용)
| 기반 | 위치 | P2 활용 |
|------|------|---------|
| 알림 엔진(`compute_alerts`·`reconcile_alerts`·`alert_key` SHA1·active/acked/resolved·isNew) | `alerts.py` | X4 룰 선언화·라우팅의 토대 |
| webhook 전송(`_notify`, 비PHI 집계 text) | `worker.py:69` | X4에서 Apprise 다채널로 일반화 |
| 워커 스케줄러(60s ingest·15min forecast·24h prune) | `worker.py` | X5 브리핑 잡(시각 트리거)·X4 에스컬레이션 폴 추가 |
| DES 엔진(`run_simulation`·`run_bed_sweep`·`run_er_sweep`·`calibrate`) | `sim/des.py`·`sim/calibration.py` | X6 신규 시나리오 |
| 비동기 잡(`SimJob` queued/running/done·Redis `twin:sim:queue`) | `models.py`·`routers/simulations.py` | X6 시나리오 라이브러리(저장·비교) |
| SSE 변경감지(`twin:events:ver`) | `routers/stream.py` | X4 알림 상태변화 즉시 반영(기존) |
| 설정(pydantic `TWIN_*`)·메트릭(텍스트 게이지)·테스트(sqlite+fakeredis) | `config.py`·`metrics.py`·`tests/` | 동일 패턴 |

### 0.1 의존성 추가
- `requirements.txt`: **`apprise`**(BSD-2, 순수 Python, 경량) · **`ortools`**(Apache-2.0, CP-SAT — X6b 수술실 스케줄; manylinux wheel·CPU). Ciw는 X6 전동흐름 **PoC 한정**이라 별도 PR에서 평가(본 설계 필수 아님).
- ⚠️ ortools wheel 크기(~50MB+)·import 비용 → **워커에서만 import**(API 미로드), 빌드 후 이미지 크기·메모리 실측. 초과 시 X6b를 별도 프로파일로 격리.

---

## 1. X4 — 알림 라우팅·에스컬레이션 엔진

### 1.1 규칙 모델: `AlertRule` (신규 테이블, Alembic 0004)
```
AlertRule(id PK, name, enabled, match_type(알림 type glob, 예 "patient_*"|"*"), match_severity(high|medium|*),
          channels(JSON: ["slack","ntfy-oncall"]), escalate_after_min(int|null), escalate_channels(JSON|null),
          dedup_window_min(int, 기본 30), quiet_hours(JSON: {tz, ranges:[["22:00","07:00"]], except_severity:["high"]}),
          created_at, updated_at)
```
- 관리자 CRUD: `GET/POST/PUT/DELETE /api/v1/alert-rules`(audit 라우터처럼 `X-Twin-Role: admin` 게이트). 비PHI.
- 채널 정의: `AlertChannel(name PK, kind(apprise_url|webhook), target(Apprise URL — .env 비밀 참조키), enabled)`. URL 비밀은 .env(메모리 미저장), DB엔 참조키만.
- **M1 — 채널 관리 API**: `GET/POST/PUT/DELETE /api/v1/alert-channels`(관리자 게이트) 추가. POST는 `target`에 .env 참조키만 받음(실 URL은 .env). 또는 채널은 마이그레이션/시드 provisioned로 명시 — **CRUD 채택**(런타임 관리성).

### 1.2 디스패처: `twin/alert_dispatch.py` (신규)
```
route(alert) -> list[(rule, channels)]      # 매칭 규칙 평가(type glob·severity)
is_muted(rule, now) -> bool                  # quiet_hours ∩ now, except_severity 제외 (Alertmanager mute_time 시맨틱)
is_deduped(rule, alert_key, now) -> bool     # Redis twin:alert:sent:{rule}:{key} TTL=dedup_window (group/repeat_interval 시맨틱)
dispatch(alerts):                            # 워커 reconcile 후 호출 — 신규/재발(isNew)만
  for a in alerts where isNew:
    for rule, chans in route(a):
      if is_muted or is_deduped: continue
      apprise_send(chans, _safe_text(a))     # 비PHI: 기존 _notify 집계 메시지 규약 재사용
      mark_sent(rule, a.key); record_dispatch(a, rule, chans)  # 이력
```
- **Apprise 통합**: `apprise.Apprise(); ap.add(channel.target); ap.notify(title, body)`. 채널 target은 .env(`TWIN_CH_SLACK`·`TWIN_CH_NTFY` 등) → DB 참조키로 해석.
- **에스컬레이션**: 워커 1분 폴 잡 `_escalation_poll` — `escalate_after_min` 경과 & 여전히 `status==active`(미ACK)인 알림 → `escalate_channels`로 1회 재발송(`twin:alert:escalated:{key}` 플래그로 중복방지).
- **M2 — 경과시간 기준**: "경과"는 `AlertState.first_seen`(알림 최초 발생, reconcile에서 보존됨) 기준 = `now - first_seen ≥ escalate_after_min`. `active_alerts()`가 이미 `firstSeen`을 노출하므로 폴 잡은 이 값으로 계산. resolved→재활성 시 first_seen 유지(재발은 신규 dispatch가 처리).
- **L1 — 다중 매칭**: 한 알림에 여러 규칙 매칭 시 **전 규칙 발화(규칙별 dedup)** — `route`가 리스트 반환하는 이유. 수용기준 ③은 "동일 규칙×동일 키" 기준으로 판정.
- **하위호환**: 규칙 0개 또는 테이블 미존재 시 기존 `_notify`(단일 `TWIN_ALERT_WEBHOOK`) 폴백 — 무영향.

### 1.3 발송 이력: `AlertDispatch` (신규, 감사용)
```
AlertDispatch(id PK, ts, alert_key, alert_type, severity, rule_name, channels(JSON), result(sent|muted|deduped|failed), escalated(bool))
```
- 조회: `GET /api/v1/alert-rules/dispatches?since=&limit=`(관리자). 비PHI(알림 키·유형만). 발송율 메트릭 `twin_alert_dispatched_total{result}`.

### 1.4 메트릭·웹
- `/metrics`: `twin_alert_rules_active`·`twin_alert_dispatched_total{result="sent|muted|deduped|failed"}`·`twin_alert_escalated_total`.
- 웹(감사 대시보드 또는 신규 `/alert-rules` 관리자 페이지): 규칙 목록 CRUD·발송 이력 타임라인·중복억제/뮤트 카운트.

### 1.5 수용기준
① 규칙 CRUD(관리자 전용·403 게이트) ② 에스컬레이션 1체인(미ACK N분→상위 채널 1회) ③ 중복억제(같은 키 dedup_window 내 재발송 0) ④ quiet_hours 뮤트(except_severity 통과) ⑤ Apprise 멀티채널 1종 발화 ⑥ 발송 이력 감사·비PHI 단언 ⑦ 규칙 0개 시 기존 webhook 폴백.

---

## 2. X5 — 일일 운영 브리핑 · 시프트 요약

### 2.1 생성기: `twin/briefing.py` (신규)
```
build_briefing(db, window="24h"|"12h") -> dict   # 전부 비PHI 집계
  · 점유: 병상/ICU 현재+24h 평균(twin_states 집계) · ER 평균대기·도착수 · OR 가동
  · 알림: 기간내 신규/해소 건수·유형별 top · 미해소 고위험 수
  · 고위험 환자 수(보드 집계, 식별자 없음) · 악화 추세 환자 수(X2)
  · 예측 요약(X1): 병상 포화 ETA·24h 피크 점유
  · 생성시각·window·데이터 신선도
render_markdown(briefing) -> str                 # webhook/내보내기용
```
- 환자 식별자·임상 텍스트 **미포함**(운영 단위 집계만). 개별 SBAR는 기존 기능과 구분.

### 2.2 스케줄·API
- 워커: `_scheduled_briefing` — `BRIEFING_TIMES`(기본 `["07:00","19:00"]`)에 생성 → Redis `twin:briefing:latest` 캐시 + X4 디스패치(brief 채널) 발송.
- **H3 — cron 타임존**: 현 `BackgroundScheduler()`는 tz 미지정(UTC 기본). 브리핑은 `CronTrigger(hour, minute, timezone=ZoneInfo(settings.briefing_tz))`로 **명시 바인딩**(KST 07:00/19:00 정확 발화). 시각별 잡을 `BRIEFING_TIMES` 파싱 후 각각 등록.
- `GET /api/v1/briefing?window=24h` — 최신 캐시 또는 즉시 생성. **M3 — 역할 게이트**: `require_ops_role`(`{admin, clinician, doctor}` — `doctor`는 기존 코드의 의사 역할 별칭, 간호 제외. 운영 의사결정 도구, P1 What-if와 동일 정책). export 엔드포인트도 동일 게이트 공유.
- `GET /api/v1/briefing/export?format=md|csv` — 다운로드. **L2 — CSV 형상**: 평탄 `section,key,value` 행(블록별 섹션 라벨) — 중첩 dict를 평탄화.
- 메트릭: `twin_briefing_generated_total`.

### 2.3 웹·수용기준
- 대시보드 상단 "오늘의 브리핑" 카드(접이식, 핵심 KPI+예측+알림 요약).
- **수용기준**: ① 스케줄 생성·캐시·조회 ② md/csv export ③ webhook 발송 ④ **PHI 미포함 단언 테스트**(식별자·임상텍스트 부재) ⑤ window 12h/24h.

---

## 3. X6 — 시뮬 시나리오 확장 + 라이브러리

### 3.1 신규 시나리오 (DES — 기존 `run_simulation` 확장)
- **OR 스케줄 스윕**(`scenario_type="or_capacity"`): 수술실 수 × 케이스 도착 → 가동률·대기. `run_or_sweep` (bed/er sweep 패턴 복제, calibrate에 `or_*` 추가 — HIS surgery_schedule 캘리브).
- **서지**(`scenario_type="er_surge"`): ER 도착률 K배 스파이크 → 대기·전원 필요량. **PACER 커플링**: ICU 가용이 구속 제약 → 초과 시 수술 처리량 캡(파라미터 `icu_cap`). STARS 시나리오 객체 패턴 차용.
- **병동 전동**(`scenario_type="ward_transfer"`): 병동 간 전동 그래프 → 병목. **Ciw PoC는 별도 PR**(본 설계는 SimPy 라우팅 근사로 시작, Ciw 비교는 후속).

> **H1 — 시나리오 허용목록**: `routers/simulations.py`의 `_ALLOWED={"bed_capacity","er_staffing"}`에 **`or_capacity`·`er_surge`·`ward_transfer`·`or_optimize` 추가**(없으면 422 `INVALID_SCENARIO`).
> **(구현 후 doc-sync)** P2 시나리오는 `calibrate()`를 거치지 않고 워커가 `run_p2_scenario`/`optimize_or_schedule`로 **직접 라우팅**(params 자체 캘리브) — `sim/calibration.py`에 or_* 분기를 두면 dead code라 추가하지 않음. 기존 bed/er만 calibrate 경유.

### 3.2 X6b — 수술실 블록 스케줄 최적화 (OR-Tools CP-SAT)
- `twin/sched/or_schedule.py` (신규, **워커에서만 import**):
```
optimize_or_schedule(cases:[{id,duration,surgeon,required_room_type}], rooms:[{id,type,avail_window}],
                     surgeons_avail) -> {assignments:[{case,room,start,end}], utilization, makespan, unscheduled}
  · CP-SAT: 각 케이스 interval var, room별 NoOverlap, surgeon별 NoOverlap, room_type 매칭, avail_window 제약
  · 목적: makespan 최소화 또는 가동률 최대화(가중)
  · 시간 상한(solver max_time_in_seconds) — 단일 VM 보호
```
- 잡 경로: `scenario_type="or_optimize"` → 워커가 CP-SAT 실행 → 결과 `SimJob.result`. 입력은 HIS surgery_schedule 또는 합성 케이스.
- **H2 — 워커 분기 명시**: `worker._process_job`는 현재 모든 잡을 `run_simulation`(DES)으로 보냄. **`scenario_type=="or_optimize"`는 별도 분기** → `or_schedule.optimize_or_schedule`(CP-SAT) 호출(DES 경로 우회). 나머지 신규 시나리오(or_capacity·er_surge·ward_transfer)는 DES 경로(`run_simulation`) 유지.
- **역할 분리 명시**: DES(`or_capacity`)=가동률 평가, CP-SAT(`or_optimize`)=배치 해 산출.

### 3.3 시나리오 라이브러리
- `SimScenario`(신규: id, name, scenario_type, params JSON, created_by, created_at) + 결과는 기존 `SimJob` 참조.
- API: `POST/GET/DELETE /api/v1/scenarios`(명명 저장) · `GET /api/v1/scenarios/compare?a=&b=`(두 잡 결과 델타). 시드 고정(`params.seed`)으로 재현성. **L3 — 비교 제약**: `a`·`b`의 `scenario_type`이 다르면 422(`INVALID_COMPARE`) — 동일 타입 결과만 델타 의미 있음.
- 웹: 시나리오 저장·목록·A/B 비교 뷰(기존 sweep UI 확장).

### 3.4 수용기준
① 신규 시나리오 3종(or_capacity·er_surge·ward_transfer) 캘리브·실행 ② OR-Tools `or_optimize` 1해 산출(가동률·미배정 보고) ③ 시나리오 저장/조회/삭제 ④ A/B 비교 델타 ⑤ 시드 고정 재현성 ⑥ ortools 워커 한정 import(API 미로드) 단언.

---

## 4. 설정 추가 (config.py)
```python
# X4
alert_dedup_default_min: int = 30        # ALERT_DEDUP_DEFAULT_MIN
alert_escalation_poll_sec: int = 60      # ALERT_ESCALATION_POLL_SEC
twin_ch_slack: str = ""                  # TWIN_CH_SLACK (Apprise URL, .env)
twin_ch_ntfy: str = ""                   # TWIN_CH_NTFY
twin_ch_brief: str = ""                  # TWIN_CH_BRIEF (브리핑 채널)
# X5
briefing_times: str = "07:00,19:00"      # BRIEFING_TIMES (KST, 쉼표구분)
briefing_tz: str = "Asia/Seoul"          # BRIEFING_TZ
# X6
or_optimize_max_sec: float = 10.0        # OR_OPTIMIZE_MAX_SEC (CP-SAT 시간 상한)
sim_scenario_max: int = 100              # SIM_SCENARIO_MAX (라이브러리 상한)
```

## 5. 구현 순서 (Do 체크리스트)
1. 의존성(apprise·ortools) + Alembic 0004(AlertRule·AlertChannel·AlertDispatch·SimScenario)
2. **X4**: alert_dispatch.py → 워커 dispatch 배선 + 에스컬레이션 폴 → /alert-rules CRUD·이력 → 메트릭 → 폴백 검증 → 웹 관리 페이지
3. **X5**: briefing.py → 워커 cron 잡 → /briefing·export → 대시보드 카드
4. **X6**: 시나리오 3종(des) → or_schedule.py(CP-SAT) → SimScenario·compare → 웹
5. 테스트·CI·배포·라이브 검증

## 6. 파일 변경 목록
| 파일 | 변경 |
|------|------|
| `twin/alert_dispatch.py`·`twin/briefing.py`·`twin/sched/or_schedule.py`·`twin/routers/alert_rules.py`(룰+채널 CRUD)·`twin/routers/briefing.py`·`twin/routers/scenarios.py` | 신규 |
| `twin/models.py`·`alembic/versions/0004_*.py` | AlertRule·AlertChannel·AlertDispatch·SimScenario |
| `twin/worker.py` | dispatch 배선·에스컬레이션 폴·브리핑 cron |
| `twin/sim/des.py`·`twin/sim/calibration.py` | or_capacity·er_surge·ward_transfer |
| `twin/routers/simulations.py`·`twin/config.py`·`twin/routers/metrics.py`·`requirements.txt`·`twin/main.py` | 시나리오 허용·설정·메트릭·apprise/ortools·라우터 등록 |
| `twin-web/app/alert-rules`·`app/page.tsx`(브리핑 카드)·시나리오 비교 UI | 웹 |
| `tests/test_alert_dispatch.py`·`test_briefing.py`·`test_or_schedule.py`·`test_scenarios.py` | 신규 |

## 7. 테스트 계획 (sqlite+fakeredis)
- **X4**: 룰 매칭(glob·severity)·뮤트(quiet_hours·except)·dedup(window 내 0회)·에스컬레이션(미ACK→상위 1회)·폴백(룰0→기존 webhook)·CRUD 403 게이트·발송 이력 비PHI 단언. Apprise는 mock(notify 호출 검증, 실제 전송 안 함).
- **X5**: 브리핑 집계 정확성·md/csv·**PHI 부재 단언**(patientRef·임상텍스트 없음)·window 12/24h.
- **X6**: 3종 시나리오 실행·CP-SAT 해 유효성(겹침 없음·room_type 매칭·미배정 보고)·시간상한 준수·시나리오 CRUD·A/B 델타·시드 재현성·ortools API 미import 단언.
- 기존 124건 무회귀.

## 8. 리스크
| 리스크 | 대응 |
|--------|------|
| ortools 이미지/메모리 증가 | 워커 한정 import·빌드 후 실측·초과 시 별도 프로파일. API 컨테이너 미로드 단언 테스트 |
| 알림 폭주(X4 다채널) | dedup·에스컬레이션 1회·발송율 메트릭·quiet_hours. 외부 전송은 Apprise mock으로 테스트(실발송 0) |
| 브리핑 PHI 누출 | 집계 전용 빌더·단언 테스트·기존 비PHI 규약(news2_high 등) 재사용 |
| CP-SAT 무한해 | max_time_in_seconds 상한·미배정 명시 반환 |
| 채널 비밀 노출 | .env만(메모리 미저장), DB엔 참조키. 발송 이력에 URL 미기록 |
- 공통: 비PHI 단언·CI green·무회귀·관리자 게이트(룰/이력).

## 9. 검증 이력
- 2026-06-10: design-validator **pass-with-notes**(9건: high 3·med 3·low 3) → **전 9건 반영**:
  - high: H1 시나리오 허용목록(§3.1)·H2 `or_optimize` 워커 분기(§3.2 CP-SAT≠DES)·H3 브리핑 cron 타임존(§2.2 `CronTrigger(timezone=ZoneInfo)`).
  - med: M1 채널 CRUD 추가(§1.1)·M2 에스컬레이션 경과기준=`first_seen`(§1.2)·M3 브리핑 역할 게이트 `{admin,clinician}`(§2.2).
  - low: L1 다중 매칭=전 규칙 발화·규칙별 dedup(§1.2)·L2 CSV `section,key,value` 평탄(§2.2)·L3 compare 동일 타입 제약 422(§3.3).
  - 코드 실측 확인: 모듈은 `services/twin/twin/` 패키지(설계 `twin/` 접두사와 일치), `require_admin`+`X-Twin-Role` 게이트·`{error:{code,message}}` 규약·`_notify` 폴백·`active_alerts().firstSeen` 재사용 가능.

## 10. 다음 단계
1. `/pdca do platform-expansion-v2-p2` — §5 순서 구현(X4→X5→X6).
2. 라이브 배포 후 분석·보고서.
