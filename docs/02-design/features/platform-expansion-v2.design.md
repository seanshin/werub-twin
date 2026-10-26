# Design: 플랫폼 확장 v2 — P1 (X1 운영예측 · X2 위험 궤적 · X3 SSE 실시간)

> PDCA: Design / 작성: 2026-06-10 · Plan: [platform-expansion-v2](../../01-plan/features/platform-expansion-v2.plan.md)
> 범위: **P1(X1~X3)만 상세 설계**. P2(X4~X6)·P3(X7~X9)는 해당 사이클 진입 시 별도 설계.
> 불변식: 무영향 · 하이브리드 PHI(비PHI 파생만 저장) · 검증 우선(MAPE/한계 노출) · CI green.

## 0. 공통 기반 (실측 앵커)
| 기반 | 위치 | 활용 |
|------|------|------|
| `TwinState(twin_id, ts, state)` 복합 인덱스 | `twin/models.py:41` | X1·X2 시계열 원천 (60s append, 현재 무기한 축적) |
| 상태 조회 API `GET /twins/{id}/state?from&to&limit` | `routers/twins.py:48` | 시리즈 로딩 패턴 재사용 |
| 워커 APScheduler(60s ingest → `reconcile_alerts` → webhook) | `worker.py:113` | X1 예측잡·X2 룰·보존정책 잡 추가 지점 |
| 알림 엔진(SHA1 키·active/acked/resolved·isNew 중복억제) | `alerts.py:13~128` | X1·X2 신규 룰 2종 추가 지점 |
| SSE 패턴(`StreamingResponse`, `X-Accel-Buffering: no`) | `routers/organ.py:103` | X3 골격. **twin-web 프록시 스트리밍 지원 확인됨**(`route.ts:33` `r.body` 직결) |
| Redis(동기 redis-py, `twin:sim:queue`·`twin:ingest_status`) | `db.py:35` | X1 예측 캐시·X3 변경감지 버전키 (pub/sub 미도입 유지) |
| 메트릭(수동 텍스트 게이지) | `routers/metrics.py` | 신규 게이지 동일 패턴 |
| 설정(pydantic BaseSettings, `TWIN_*`) | `config.py` | 신규 플래그/임계 추가 |
| 테스트(sqlite+fakeredis, `conftest.py`) | `tests/` | 동일 하니스로 신규 테스트 |

### 0.1 의존성 추가
- ~~`requirements.txt`: **`statsmodels`**(pandas·scipy 동반 — Holt-Winters용)~~ → **구현 시 §9 컨틴전시 발동: numpy 자체 가법 HW 채택**(동일 수식, 의존성·이미지 증가 0, requirements.txt 무변경 — numpy 2.2.1 기존재). 워커 1GB 내 안전.

### 0.2 선행 소작업 (S1) — ops-summary state에 병상 블록 추가
- 현 `ops-summary` state엔 icu/er/or만 있고 **병상 점유는 없음** → X1의 단일 시리즈 원천을 위해 ops 인제스트에서 `beds: {total, occupied, occupancyRate}` 추가 append (`ingest/ops_ingest.py`). 비PHI 집계, 기존 소비자 무영향(추가 필드).

### 0.3 보존정책 (S2) — `twin_states` 프루닝 잡 (Plan §6 리스크 대응)
- 워커 일일잡 `prune_twin_states`: ① 30일 초과분은 **시간당 1행으로 다운샘플**(첫 행 유지) ② `TWIN_STATE_RETENTION_DAYS`(기본 730) 초과분 삭제. 배치 삭제(LIMIT 루프)로 락 최소화. 메트릭 `twin_states_rows`·`twin_states_pruned_total` 노출.

---

## 1. X1 — 운영 단기예측 (bed_occupancy · icu_occupancy · er_wait)

### 1.1 모듈: `twin/forecast.py` (신규)
```
load_series(db, metric, days=14) -> list[(ts, value)]   # twin_states에서 추출
  bed_occupancy ← ops-summary.state.beds.occupancyRate (S1)
  icu_occupancy ← ops-summary.state.icu.occupancyRate
  er_wait       ← ops-summary.state.er.avgWait
resample(series, bin="15min") -> pandas.Series           # 평균, 결측 ffill(상한 4bin)
fit_forecast(series, horizon_h) -> ForecastResult
  · 충분(≥2일): Holt-Winters(ExponentialSmoothing, additive trend+seasonal, period=96)
  · 부족(<2일): naive(이동평균) 폴백 + insufficientHistory=true
  · <14일: meta.shortHistory=true (경고 표기용)
backtest(series) -> mape                                  # 마지막 24h 홀드아웃 재학습→MAPE
ForecastResult = {points:[{ts, value, lo, hi}], mape, model, trainDays, flags}
  · CI: 잔차 표준편차 기반 ±1.96σ (단순·정직 표기)
```
- 값 클램프: ratio 지표는 [0,1], er_wait는 ≥0.

### 1.2 워커 잡: `_scheduled_forecast` (15분 주기, `FORECAST_INTERVAL_SEC=900`)
- 3개 지표 × **24h 시리즈 1회만 산출** → Redis `twin:forecast:{metric}` (JSON, TTL 2×주기). API는 캐시만 읽음(요청 시 재계산 없음 → 응답 즉시·부하 0).
- **horizon 일원화**: 캐시는 24h 단일 시리즈. API `horizon=6|12`는 **이 24h 시리즈의 절단**(별도 캐시 없음). 메트릭 게이지는 같은 시리즈에서 +1h/+6h/+24h 시점 값 추출.
- **포화 ETA**: 예측 점유율이 `bed_capacity_threshold`(0.9 — 기존 알림 룰 상수, §4에서 설정으로 승격) 이상이 되는 최초 시각 → `saturationEta` 필드.

### 1.3 API: `GET /api/v1/kpi/forecast` (routers/kpi.py 확장)
```
?metric=bed_occupancy|icu_occupancy|er_wait & horizon=6|12|24 (기본 24)
→ { data: { metric, horizon, generatedAt, points:[{ts,value,lo,hi}…(15min 간격, horizon 절단)],
            saturationEta|null, model:{name, trainDays, mape, insufficientHistory, shortHistory} },
    meta: { source:"twin-forecast", cached:true } }
```
- 캐시 미존재(워커 미가동·초기) → 503 아닌 `{data:null, meta:{reason:"not_ready"}}` 200 (graceful).

### 1.4 예측 알림 룰: `forecast_bed_saturation` (alerts.py 추가)
- 조건: `twin:forecast:bed_occupancy`.saturationEta ≤ now+`forecast_saturation_alert_h`(기본 12h, §4) → severity **medium**.
- 키 = `forecast_bed_saturation:beds`(ETA 미포함 → ETA 변동으로 재발화 안 함, 기존 isNew 중복억제 그대로). 메시지: "병상 포화 예상 {ETA} (현재 {now%}→예측 {peak%})" — 비PHI.

### 1.5 메트릭·대시보드
- `/metrics`: `twin_forecast_value{metric,horizon="1h|6h|24h"}` · `twin_forecast_mape{metric}` · `twin_forecast_insufficient{metric}`.
- twin-web 대시보드: KPI 카드에 예측 미니 스파크라인(실측+예측 점선+CI 밴드)·포화 ETA 배지. `insufficientHistory`면 "학습 데이터 축적 중(N일)" 표기 — 숨기지 않음.

---

## 2. X2 — 환자 위험 궤적 감지

### 2.1 모듈: `twin/risk/trajectory.py` (신규)
```
compute_trajectory(points:[(ts, riskScore)]) -> {slopePerDay, current, ewmaDelta, deteriorating, severity}|None
  · 윈도: TRAJ_WINDOW_HOURS=24, 최소 TRAJ_MIN_POINTS=8 (미만 → None, 미산출 사유 표준화)
  · slope = 최소제곱 회귀 기울기(/day, numpy.polyfit) · ewmaDelta = EWMA(α=0.3) 최근-직전
  · deteriorating = slope ≥ TRAJ_SLOPE_THRESHOLD(0.15/day)
  · severity: slope≥0.3/day 또는 (slope≥0.15 & current≥0.5) → high, 그 외 deteriorating → medium
```
- 원천 = patient twin `state.riskScore`(이미 적응 게이트·비PHI 파생 경유) — 추가 PHI 접근 없음. `aiStatus` 열화/미적용 시점 제외는 **riskScore=null 커플링**으로 충족(상류 게이트가 해당 시점 riskScore를 미산출 → null 필터가 자동 제외, 별도 aiStatus 필터 불요).
- **적응 제외 명시 경로**: 상류 적응 매트릭스가 미적용 코호트(소아 등)의 riskScore를 미산출(null)로 두므로, **riskScore 부재 시점 제외 → 유효 포인트 < TRAJ_MIN_POINTS면 `trajectory:null + reason:"not_applicable_or_insufficient"`** 로 사유 표준화(은폐 금지). 테스트에 적응 미적용 케이스 포함(§7).

### 2.2 알림 룰: `patient_risk_deteriorating` (alerts.py 추가)
- 워커 reconcile 시 patient twin 전체의 최근 24h states를 **단일 쿼리**(`twin_id IN …, ts ≥ now-24h`)로 로드 → twin별 궤적 계산 → deteriorating이면 알림(target=twin_id).
- **비PHI 확인**: target=twin_id는 FHIR 논리 id 기반 표면 식별자로 기존 `patient_high_risk` 룰과 동일 정책. webhook 페이로드는 기존 형식(건수 집계 `text`+`by_type`)이라 target 자체가 외부 발송되지 않음.
- **부하 상한**: 쿼리 규모 = 환자 트윈 수 × 24h 포인트(현재 5명 × ~1440행). 트윈 수 증가 대비 `LIMIT`(트윈당 최신 1500행) 적용 — 워커 1GB 내 안전.
- 기존 `patient_high_risk`(절대값)와 별개 키 → 동시 발화 가능(의도: "낮지만 급악화" 포착이 목적).

### 2.3 API·워크리스트·히트맵
- `GET /patients/{id}/trend` 응답에 `trajectory:{slopePerDay, deteriorating, severity, windowHours, points}` 블록 추가 (산출 불가 시 `trajectory:null + reason`).
- 워크리스트(`patients.py /worklist`) 정렬점수: `기존(알림×위험) + TRAJ_WORKLIST_WEIGHT(기본 0.3)×max(slopePerDay,0)` — 가중치 설정형.
- `GET /api/v1/kpi/patients?metric=risk_heatmap` → 최근 24h `병동 × 4h버킷` 평균 riskScore 행렬(비PHI 집계, 환자 식별자 없음). 대시보드 히트맵 카드 + Patient-360 추세 차트에 기울기 배지(↗ high=적색).

---

## 3. X3 — SSE 실시간 대시보드

### 3.1 변경 감지: Redis 버전키 (pub/sub 미도입 — 단순성 유지)
- 워커가 ① ingest 사이클 완료 ② `reconcile_alerts` 변경 발생 시 `INCR twin:events:ver` (+`SET twin:events:last` JSON `{kind, ts}`).
- 동기 redis-py 그대로 — API SSE 제너레이터가 2s 간격으로 ver 비교(폴링은 Redis GET 1회 = ~0 비용), 변경 시에만 DB 집계 1회 후 이벤트 방출. **알림 반영 지연 ≤ 인제스트 직후 2s** (수용기준 충족).

### 3.2 엔드포인트: `GET /api/v1/stream/dashboard` (신규 `routers/stream.py`)
```
헤더: text/event-stream · Cache-Control: no-cache · X-Accel-Buffering: no (organ.py 패턴)
이벤트:
  event: snapshot  (접속 직후 1회) data: {kpi: compute_summary(), alerts:[…active]}
  event: update    (ver 변경 시)   data: 동일 구조
  event: ping      (15s 무변경 시) data: {}        ← 프록시/nginx 타임아웃 방지
가드: 표준 인증 의존성 적용(※ organ/stream과 달리 필수 — 집계라도 무인증 노출 금지),
     동시 접속 STREAM_MAX_CLIENTS=20 초과 시 503, 연결당 최대 수명 30분(재접속 유도).
페이로드: compute_summary/alerts 기존 형식 그대로 — 전부 비PHI 집계(환자 식별자 없음).
```

### 3.3 클라이언트 (twin-web `app/page.tsx`)
- `EventSource("/api/twin/api/v1/stream/dashboard")` — 프록시 스트리밍 지원 확인됨(`route.ts:33`).
- `update` 수신 → 기존 setState 재사용. **onerror → EventSource close 후 기존 15s 폴링으로 폴백**(기존 코드 경로 보존), 60s 후 재연결 1회 시도. 연결 상태 점 표시(실시간●/폴링○).

---

## 4. 설정 추가 (config.py)
```python
forecast_enabled: bool = True            # FORECAST_ENABLED
forecast_interval_sec: int = 900         # FORECAST_INTERVAL_SEC
forecast_min_days: float = 2.0           # FORECAST_MIN_DAYS (미만=naive 폴백)
forecast_saturation_alert_h: int = 12    # FORECAST_SATURATION_ALERT_H (포화 알림 사전 시간)
bed_capacity_threshold: float = 0.9      # BED_CAPACITY_THRESHOLD (기존 알림 룰 하드코딩 0.9 → 설정 승격, 룰·ETA 공용)
traj_window_hours: int = 24              # TRAJ_WINDOW_HOURS
traj_min_points: int = 8                 # TRAJ_MIN_POINTS
traj_slope_threshold: float = 0.15       # TRAJ_SLOPE_THRESHOLD (/day)
traj_worklist_weight: float = 0.3        # TRAJ_WORKLIST_WEIGHT
stream_max_clients: int = 20             # STREAM_MAX_CLIENTS
twin_state_retention_days: int = 730     # TWIN_STATE_RETENTION_DAYS
```

## 5. 구현 순서 (Do 체크리스트)
1. **S1** ops-summary `beds` 블록 + **S2** 프루닝 잡 (+메트릭) — X1 전제
2. **X1** `forecast.py` → 워커 잡 → `/kpi/forecast` → 알림 룰 → 메트릭 → 웹 카드
3. **X2** `trajectory.py` → 알림 룰 → `/trend` 확장 → 워크리스트 가중 → 히트맵 → 웹 배지/카드
4. **X3** 워커 버전키 → `routers/stream.py` → 웹 EventSource+폴백
5. 테스트·CI·배포(deploy.sh) → 라이브 검증

## 6. 파일 변경 목록
| 파일 | 변경 |
|------|------|
| `twin/forecast.py` · `twin/risk/trajectory.py` · `twin/routers/stream.py` | 신규 |
| `twin/ingest/ops_ingest.py` | S1 beds 블록 |
| `twin/worker.py` | forecast 잡·prune 잡·events ver INCR |
| `twin/alerts.py` | 룰 2종(`forecast_bed_saturation`·`patient_risk_deteriorating`) |
| `twin/routers/kpi.py` | `/kpi/forecast`·`risk_heatmap` |
| `twin/routers/patients.py` | trend trajectory·worklist 가중 |
| `twin/routers/metrics.py` · `twin/config.py` | 게이지·설정 (requirements.txt 무변경 — §0.1 numpy 채택) |
| `twin-web/app/page.tsx`(+컴포넌트) · `app/patient/[id]` | 예측 카드·히트맵·SSE·기울기 배지 |
| `tests/test_forecast.py` · `test_trajectory.py` · `test_stream.py` | 신규 |

## 7. 테스트 계획 (sqlite+fakeredis 하니스)
- **forecast**: 합성 사인+추세 시리즈 주입(states 시드) → 예측 형상·클램프·naive 폴백(<2일)·MAPE 산출·`not_ready` 응답.
- **trajectory**: 상승/하강/플랫/포인트부족/**적응 미적용(riskScore null → not_applicable 사유)** 5케이스 → slope·severity·None 사유. 워크리스트 가중 반영. 히트맵 비PHI(키에 patientRef 부재 단언).
- **stream**: ver 변경 → update 이벤트 수신(TestClient stream)·접속 상한 503·무인증 401.
- **알림**: 룰 2종 발화·isNew 중복억제·webhook 페이로드 비PHI 단언.
- **프루닝**: 시드 후 다운샘플/삭제 행수 검증.
- 기존 106건 무회귀(Plan §6의 "26+"는 구버전 수치 — 106이 현행).

## 8. 수용기준 매핑 (Plan §3 대비)
| Plan 수용기준 | 설계 반영 |
|---|---|
| X1: 3지표 예측 API+차트 / 예측 알림 / MAPE 노출 / 비PHI | §1.3 / §1.4 / §1.1·1.5 / §7 단언 |
| X2: 악화 알림(임계 설정형) / 워크리스트 궤적 / 히트맵 / 적응 경유 | §2.2 / §2.3 / §2.3 / §2.1(riskScore=게이트 후 파생) |
| X3: 반영 ≤2s / 폴백 / PHI 미포함 / 부하 스모크 | §3.1 / §3.3 / §3.2 / §7 |
| 공통: 메트릭·CI·보존정책 | §1.5·S2·§7 |

## 9. 리스크 메모
- statsmodels 도입으로 이미지 크기·워커 메모리 증가 → 빌드 후 실측, 1GB 상한 내 확인(초과 시 X1만 별도 경량 구현으로 전환: numpy 자체 HW 구현).
- SSE 30분 수명·상한 20은 단일 VM 보호 장치 — 운영 중 조정은 env로.
- 예측은 **운영지표 한정** — 모든 응답 meta에 `scope:"operational"` 및 웹 disclaimer 유지.

## 10. 검증 이력
- 2026-06-10: design-validator **pass-with-notes** → medium 4건 반영(horizon 절단 일원화 §1.2 · `bed_capacity_threshold` 설정 승격 §4 · 포화 알림 사전시간 설정화 §1.4 · X2 적응 제외 명시 경로+테스트 §2.1/§7), 보안 확인(target=twin_id 비PHI 표면 식별자·webhook 미발송 §2.2). twin-web 프록시 SSE 스트리밍 통과(`route.ts:33` `r.body` 직결)는 2026-06-10 코드 실측으로 확인됨.
- 2026-06-10 (구현 후): gap-detector **Match 96%** ([분석](../../03-analysis/platform-expansion-v2.analysis.md)) — §9 컨틴전시 발동 기록(numpy HW, statsmodels 미도입·requirements.txt 무변경), §2.1 riskScore=null 커플링 명기. 편차 4건 전부 수용, must-fix 0.
