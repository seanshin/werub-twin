# Design: 플랫폼 확장 v2 — P3 (X9 감사 이상탐지 · X7 RAG 팀공유+근거 · X8 기기 정밀화)

> PDCA: Design / 작성: 2026-06-10 · Plan: [platform-expansion-v2](../../01-plan/features/platform-expansion-v2.plan.md) §3 P3
> 선행: P1·P2 라이브. 본 설계는 감사(E7)·지식 RAG·기기 PdM 토대를 재사용.
> 불변식: 무영향 · 비PHI(집계·접근사실만) · 검증 우선 · 단일 VM·GPU없음 · CI green.

## 0. 공통 기반 (실측 앵커)
| 기반 | 위치 | P3 활용 |
|------|------|---------|
| `AuditLog(ts·actor_uid·action·resource·endpoint·source_ip)` + `(actor_uid,ts)` 인덱스 | `models.py:69` | X9 시간윈도 집계 원천 |
| 감사 적재(`DBAuditHandler`·`audit.info("PHI_ACCESS resource=… endpoint=…")`) | `audit.py` | X9 분석 대상(추가 쓰기 없음) |
| 알림 엔진(`compute_alerts` 신규 type append·라이프사이클·X4 디스패치) | `alerts.py` | X9 `audit_anomaly` 알림 |
| 워커 스케줄(interval/cron 잡 추가) | `worker.py:239` | X9 분석 잡 |
| RAG 격리(`knowledge.py` owner+ns=`twin-kb`, AI `rag_search(filter={$and:[{owner},{ns}]})`) | `routers/knowledge.py`·`clients/ai.py` | X7 팀 ns·근거 결합 |
| `medical_reference(question)`(공유 KB RAG→`{answer,sources,disclaimer}`) | `clients/ai.py:114` | X7 임상 카드 근거 |
| SBAR `/handoff`·위험 `/risk-projection`·`/assist` 응답 | `routers/patients.py` | X7 근거 섹션 부착점 |
| 기기 state(`status·category·maintenanceCount·failureCount·nextInspectionDue`) + `pdm.score()` | `ingest/equipment_ingest.py`·`risk/pdm.py` | X8 정밀화 |
| 기기 KPI(`/devices` risk/compliance/status) | `routers/kpi.py:138` | X8 가동률 KPI |

### 0.1 X8 데이터 가용성 검증 (⚠️ plan 게이팅 — 결과)
- **HIS equipment에 사용/가동(utilization hours)·배정 이력 필드 없음** — 점검주기·정비이력(`maintenanceCount`·`failureCount`)·status만 존재.
- 결론(정직): X8을 **현재 데이터로 가능한 범위로 한정** — ① **고장이력 가중 위험 정밀화**(기존 PdM에 failure 가중 강화) ② **가동률 KPI = status WORKING 비율**(가동시간 아님, 명시) ③ **유지보수 일정 What-if**(동시 점검 N대 → 가용성 영향, 합성 시나리오). 진성 사용강도/배정 가중은 **HIS 필드 확보 시**로 보류(HANDOFF 추적). 의존성 추가 없음.

## 1. X9 — 감사 이상탐지 (규칙 기반·ML 불요)

### 1.1 분석기: `twin/audit_anomaly.py` (신규)
```
detect(db, now) -> list[dict]   # audit_logs 윈도 집계 → 이상 후보 (비PHI: actor·카운트만)
  화이트리스트: AUDIT_ANOMALY_WHITELIST(쉼표, 서비스계정·배치 actor 제외)
  패턴(설정 임계):
   P1 burst  : 한 actor가 윈도(AUDIT_BURST_WINDOW_MIN, 기본10분) 내 distinct resource > AUDIT_BURST_DISTINCT(기본20)
   P2 volume : 한 actor가 윈도 내 총 접근 > AUDIT_VOLUME_THRESHOLD(기본100)
   P3 offhours: 심야(AUDIT_QUIET_START~END, 기본 22~07 KST) 접근 > AUDIT_OFFHOURS_THRESHOLD(기본15)
  반환: {actor, pattern, count, window} — resource 본문 미포함(접근사실 집계만)
```
- **F1 — resource 입도**(실측): 감사 쓰기는 `resource=Patient/{id}`·`PACS/study/{uid}` 단위(`audit.info`) → **distinct resource = distinct 환자/스터디**로 의미 정확(언더카운트 없음). burst 테스트는 N개 distinct Patient/{id} 시드로 검증.
- **F2 — 비PHI 경계**: distinct 카운트는 SQL `func.count(distinct(resource))`로 **DB에서 집계만** — resource 문자열을 알림/로그/메트릭 경로로 **materialize 하지 않음**(actor·카운트만 반환). 호출측에 resource 값 미노출.
- 쿼리: `(actor_uid, ts)` 인덱스 활용 — `ts ≥ now-window` group by actor (+ count distinct resource). 부하 작음(감사 로그 한정).

### 1.2 알림 룰: `audit_anomaly` (alerts.py 추가)
- `compute_alerts`가 `detect()` 호출 → 이상 actor마다 알림: `severity=high`, `type="audit_anomaly"`, `target=f"actor:{uid}:{pattern}"`, message=비PHI 집계("actor X: P1 burst 24 resources/10min").
- **F3 — 관리자 채널 강제**(권장 아님): actor uid는 의료진 식별자이므로 `alert_dispatch.dispatch`에 **코드 가드** 추가 — `type=="audit_anomaly"`는 채널명이 `audit_anomaly_admin_channels`(설정, 기본 빈=발송안함) 화이트리스트에 든 채널로만 전송, 그 외 규칙 매칭돼도 스킵(이력엔 `result="blocked_channel"` 기록). X4 규칙 우회 불가. 수용기준에 추가.
- 기존 isNew 중복억제·X4 라우팅 재사용. 화이트리스트로 오탐 억제.

### 1.3 메트릭·웹
- `/metrics`: `twin_audit_anomalies_active`.
- 감사 대시보드(`/audit`)에 **이상탐지 카드**: 활성 이상 actor·패턴·카운트(관리자, audit 라우터 게이트 재사용).
- API: `GET /api/v1/audit/anomalies`(관리자) — 현재 이상 목록.

### 1.4 수용기준
① 패턴 3종(burst·volume·offhours) 감지 테스트 ② 화이트리스트 오탐 억제 ③ `audit_anomaly` 알림 발화 ④ 관리자 카드/API ⑤ 비PHI(resource 본문 미포함) 단언 ⑥ **F3 관리자 채널 강제**(비관리자 채널 라우팅 시 `blocked_channel`, 발송 0) ⑦ 정상 트래픽 오탐 0.

## 2. X7 — RAG 팀 공유 + 임상 카드 근거 결합

### 2.1 팀 네임스페이스
- 업로드 시 `scope` 파라미터: `personal`(기본, 현 동작) | `team`. team이면 owner는 업로더 유지하되 **`ns="team:{dept}"`**(dept = 헤더 `x-twin-dept` 또는 설정 기본). 검색 filter:
  - 개인: `{$and:[{owner:uid},{ns:"twin-kb"}]}` (현행 유지)
  - 팀: `{ns:"team:{dept}"}`(팀원 읽기, owner 무관) — 업로더만 삭제 가능(owner 체크 유지).
- `POST /knowledge/docs?scope=team` · `GET /knowledge/docs?scope=team&dept=` · `POST /knowledge/docs/ask?scope=team`. Twin DB 메타에 `scope`·`ns` 기록.
- **격리**: 팀 ns는 dept 경계 — 타 dept 검색 시 교차 누출 0(AI 서버 filter + 호출측 재필터, 기존 안전망 패턴 동일).

### 2.2 임상 카드 근거 결합
- `twin/evidence.py`(신규): `cite(keywords) -> list[{title, source, snippet}]` — `medical_reference(question)` 호출 → `sources`/`answer` 파싱(없으면 빈 배열, 카드에서 생략).
- 부착: SBAR `/handoff`·위험 `/risk-projection` 응답에 **`evidence` 섹션 추가**(질환 키워드=진단/위험인자로 조회). 온디맨드·미저장·기존 disclaimer 유지. 비PHI 키워드만 AI에 전달(환자 식별자 미전송).
- 옵션 파라미터 `?evidence=true`(기본 false — 추가 AI 호출 비용 통제, rate-limit 회피). 캐시(입력 키워드 해시) 재사용.

### 2.3 수용기준
① 팀 ns E2E(타 dept 교차 누출 0) ② 업로더만 팀 문서 삭제 ③ 근거 결합 카드 1종(SBAR 또는 위험)·출처 표기·없으면 생략 ④ 환자 식별자 AI 미전송 단언 ⑤ evidence opt-in·캐시.
> ⚠️ AI 서버 현 기능(`medical_reference`·`rag_search` filter) 전제. **go/no-go 게이트**(라이브 확인): `team:A`로 업로드 → team:A 멤버 검색 시 반환 AND team:B 검색 시 0건. 이 검증 실패 시 X7-①(팀공유) 보류, X7-②(근거)만 진행.

## 3. X8 — 기기 트윈 정밀화 (데이터 가용 범위 한정)

### 3.1 고장이력 가중 위험 (PdM 정밀화)
- `risk/pdm.py` 확장: 현 failure 가중(0.05/건·상한0.2)에 **최근성 가중** 추가 — 최근 정비(`lastMaintenanceAt`) 이후 고장 비중·`failureCount/maintenanceCount` 고장률을 반영(설정 `PDM_FAILURE_RATE_WEIGHT`). 산식 문서화(비ML, 투명).
- 하위호환: 기존 riskScore/Level 계약 유지(필드 추가만).

### 3.2 가동률 KPI
- `/api/v1/kpi/devices?metric=availability` 신규: status 기반 **가동 비율**(WORKING / total) + BROKEN·OUT_OF_SERVICE 카운트. ⚠️ **"가동시간"이 아니라 상태 스냅샷 비율**임을 meta에 명시(데이터 한계 정직).

### 3.3 유지보수 일정 What-if
- `scenario_type="maint_schedule"`(P2 시뮬 패턴): 동시 점검 N대 → 점검 중 기기 가용성 영향 추정(합성). `sim/scenarios_p2.py`에 추가 또는 신규 경량 계산. 입력=기기 수·동시 점검 수·점검 소요. 출력=점검 중 최소 가용 대수.

### 3.4 수용기준
① 가중 위험 산식 문서화·테스트(고장률 반영) ② availability KPI 1종(상태 비율·한계 명시) ③ maint_schedule What-if 1종 ④ 기존 PdM 계약 무회귀. **데이터 한계(사용/배정 필드 부재) 명시** — HANDOFF 추적 항목 추가.

## 4. 설정 추가 (config.py)
```python
# X9 감사 이상탐지
audit_anomaly_enabled: bool = True
audit_anomaly_poll_sec: int = 300
audit_burst_window_min: int = 10
audit_burst_distinct: int = 20
audit_volume_threshold: int = 100
audit_offhours_threshold: int = 15
audit_quiet_start: int = 22          # 시(KST)
audit_quiet_end: int = 7
audit_anomaly_whitelist: str = ""    # 쉼표구분 actor_uid (분석 제외)
audit_anomaly_admin_channels: str = ""  # 쉼표구분 채널명 — audit_anomaly는 이 채널로만 전송(F3)
# X7 RAG 팀
knowledge_default_dept: str = "general"
evidence_enabled: bool = True
# X8 기기
pdm_failure_rate_weight: float = 0.2
```

## 5. 구현 순서 (Do 체크리스트)
1. **X9**(소형·즉효): audit_anomaly.py → compute_alerts 배선 → 워커 잡 → /audit/anomalies·카드 → 메트릭 → 테스트
2. **X7**: knowledge 팀 ns(scope) → evidence.py → SBAR/위험 근거 부착 → 테스트(격리·식별자 미전송)
3. **X8**: pdm 고장률 가중 → availability KPI → maint_schedule What-if → 테스트 → HANDOFF 데이터한계 추적
4. CI·배포·라이브 검증

## 6. 파일 변경 목록
| 파일 | 변경 |
|------|------|
| `twin/audit_anomaly.py`·`twin/evidence.py` | 신규 |
| `twin/alerts.py` | `audit_anomaly` 룰 |
| `twin/worker.py` | 감사 분석 잡(5분) |
| `twin/routers/audit.py` | `/audit/anomalies` |
| `twin/routers/knowledge.py`·`clients/ai.py` | 팀 ns scope·filter |
| `twin/routers/patients.py` | SBAR/위험 evidence 섹션 |
| `twin/risk/pdm.py`·`twin/routers/kpi.py`·`twin/sim/scenarios_p2.py` | 고장률 가중·availability·maint_schedule |
| `twin/config.py`·`twin/routers/metrics.py` | 설정·게이지 |
| `twin-web/app/audit`·`app/patient/[id]` | 이상탐지 카드·근거 섹션 |
| `tests/test_audit_anomaly.py`·`test_evidence_team.py`·`test_pdm_x8.py` | 신규 |

## 7. 테스트 계획 (sqlite+fakeredis)
- **X9**: 3패턴 시드(burst/volume/offhours)·화이트리스트 제외·알림 발화·비PHI(resource 미포함) 단언·정상 트래픽 오탐 0.
- **X7**: 팀 ns 격리(dept A 업로드→dept B 검색 0)·**팀 reader(≠업로더) 삭제 403**(F4 교차 actor)·evidence 결합(sources 표기·없으면 생략)·환자 식별자 AI 미전송(호출 인자 단언, AI mock)·`evidence_enabled=false`/`?evidence=false` 시 AI 미호출(F5 플래그 off).
- **X8**: 고장률 가중 산식(failure 多→riskScore↑)·availability 비율(meta 한계 표기)·maint_schedule 가용성·기존 pdm 테스트 무회귀.
- 기존 140건 무회귀(plan §6 "26+"는 구버전 수치 — 140이 현행, F6).

## 8. 리스크
| 리스크 | 대응 |
|--------|------|
| X9 오탐(정상 업무를 이상으로) | 화이트리스트·설정 임계·패턴별 독립·관리자 채널 한정. 발화율 메트릭 |
| X9 actor uid 노출(의료진 식별자) | 관리자 전용 카드/API·X4 규칙으로 일반 채널 라우팅 금지 권장. resource 본문 미포함 |
| X7 AI filter 미동작(팀 ns) | 사전 라이브 확인 후 진행, 미동작 시 X7-① 보류·X7-②만 |
| X7 evidence AI 부하 | opt-in(`?evidence=true`)·키워드 캐시·rate-limit 회피 |
| X8 데이터 과대해석(가동률=가동시간 오인) | meta에 "상태 스냅샷 비율" 명시·사용/배정 필드 부재 정직 표기 |
- 공통: 비PHI 단언·CI green·무회귀·관리자/역할 게이트.

## 9. 검증 이력
- 2026-06-10: design-validator **pass-with-notes(94%)** → med 2건·low 4건 반영: F1 resource 입도 실측(`Patient/{id}` 단위, §1.1)·F2 비PHI 경계 명시(DB 집계만, §1.1)·F3 관리자 채널 코드 강제(§1.2·§1.4⑥·§4)·F4 교차 actor 삭제 테스트(§7)·F5 플래그 off 테스트(§7)·F6 테스트 수 현행화(§7)·X7 go/no-go 게이트 명시(§2.3). 코드 실측: AuditLog 인덱스·equipment 사용필드 부재·RAG 이중필터 확인.

## 10. 다음 단계
1. `/pdca do platform-expansion-v2-p3` — §5 순서(X9→X7→X8).
2. 라이브 배포 후 분석·보고서. HANDOFF에 X8 데이터·X7 AI 확인 항목 추가.
