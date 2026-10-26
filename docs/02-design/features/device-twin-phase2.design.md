# Design: Phase 2 — 의료기기/장비 디지털 트윈

> PDCA Phase: Design / Level: Enterprise / 작성일: 2026-06-08 / Status: Draft
> 선행: [Plan](../../01-plan/features/device-twin-phase2.plan.md) · [ADR-001](../ADR-001-separate-twin-service.md) · [Phase 1 Design](./phase0-backbone-phase1-ops-twin.design.md)
> 원칙: **Phase 1 트윈 서비스 확장**(분리형, HIS 소비, 무영향). 신규 인프라/레포 없음.

---

## 1. 범위

| In | Out(차기) |
|----|-----------|
| `device` 트윈 레지스트리/상태(기존 Twin 테이블 재사용), equipment 인제스트, **룰 기반 PdM 위험도**, device KPI | 실시간 IoT(MQTT), ML 기반 RUL, 정비 스케줄 자동최적화(고도) |

> 기존 `twins`/`twin_states` 테이블 재사용 → **신규 마이그레이션 불필요**(twin_type="device").

## 2. 아키텍처 (기존 확장)

```
HIS equipment(REST, EQUIPMENT_VIEW) ──equipment_ingest(폴링)──▶ device 트윈(current_state)
                                                          │
                                          risk/pdm.py(룰)─┴─▶ riskScore/riskLevel → 상태·KPI
twin-api: /api/v1/twins?type=device, /api/v1/kpi/devices   twin-worker: bed+equipment 인제스트
```
신규 파일: `ingest/equipment_ingest.py`, `risk/pdm.py`, `routers/devices_kpi.py`(또는 kpi 확장), `clients/his.py`에 equipment 메서드.

## 3. 데이터 모델 (device.v1, 기존 Twin 재사용)

```jsonc
// Twin: twin_id="device-{id}", twin_type="device", model="device.v1"
"current_state": {
  "status": "ACTIVE|MAINTENANCE|BROKEN|RETIRED|UNKNOWN",
  "category": "MRI|VENTILATOR|...",      // equipment 분류
  "location": "ward-3F | room",
  "lastMaintenanceAt": "ISO-8601 | null",
  "nextInspectionDue": "ISO-8601 | null",
  "maintenanceCount": 0,
  "failureCount": 0,
  "riskScore": 0.0,                        // 0~1 (PdM)
  "riskLevel": "low|medium|high",
  "overdueInspection": false
}
```
> 정확한 equipment 응답 필드는 **Q4(권한 확보 후 확인)** → `equipment_ingest`에서 방어적 매핑(Phase 1 bed 인제스트와 동일 패턴).

## 4. PdM 위험 룰 (risk/pdm.py) — 1차 룰 기반

| 신호 | 규칙 | 가중 |
|------|------|------|
| 점검 기한초과 | `nextInspectionDue < now` | +0.5 (overdue=true) |
| 정비 경과 | `now - lastMaintenanceAt > 정비주기(기본 180d)` 비례 | +0.0~0.3 |
| 고장 이력 | `failureCount` 많을수록 | +0.0~0.2 |

- `riskScore = min(1.0, Σ가중)`, `riskLevel`: <0.3 low / <0.6 medium / ≥0.6 high.
- 임계값은 설정값(`PDM_*` env)로 조정. 데이터 희소 시 보수적.
- (Q3) WeRU.B에 장비 예측 모델 존재 시 `ai-client`로 대체/보강 — 인터페이스만 분리해 둠.

## 5. 인제스트 (equipment_ingest.py)

- `twin-worker` 스케줄러에 equipment 폴링 추가(기존 bed 인제스트와 동일 주기 `INGEST_INTERVAL_SEC`).
- 흐름: `/equipment` 목록 + `/inspections-due` + `/maintenance-logs` 병합 → device 트윈 upsert + `pdm.score()` → `current_state` + `TwinState` 적재.
- 실패(403/오류) 시 경고 로그만, 무영향(Phase 1 패턴).

## 6. API (기존 규약 재사용, 인증 필요)

| Method | Endpoint | 설명 |
|--------|----------|------|
| GET | `/api/v1/twins?type=device` | 기기 트윈 목록/상태 (기존 라우터 그대로) |
| GET | `/api/v1/twins/{id}/state` | 상태 시계열 (기존) |
| GET | `/api/v1/kpi/devices?metric=` | `inspection_compliance`(기한준수율), `risk_distribution`(low/med/high 분포), `status_distribution`(상태 분포) |

> 구현 정합(v0.2): `utilization`(가동률)은 실시간 IoT(Q2) 미확보로 **차기**로 연기, 대신 `status_distribution` 제공. current_state에 식별용 `name`/`assetNumber` 포함.

- 응답/에러/인증: Phase 1과 동일(`{data,meta}`/`{error}`, Bearer/X-API-Key).

## 7. NFR / 운영
- 단일 VM right-size(Phase 1 동일). 폴링 인제스트, mem_limit 내. 기존 서비스 무영향.
- 테스트: `pdm.score()` 룰 단위 테스트(임계 경계), equipment 매핑 테스트.

## 8. 구현 순서 (Do 입력)
1. (선행) HIS EQUIPMENT_VIEW 권한(Q1) → `clients/his.py` equipment 메서드
2. `risk/pdm.py` 룰 + 단위 테스트
3. `ingest/equipment_ingest.py` + worker 스케줄 등록
4. `kpi/devices` 엔드포인트
5. 분석(gap) → 보고

## 9. Open Questions (Plan 승계)
| # | 항목 |
|---|------|
| Q1 | equipment 권한(403) 해소 — 선행 |
| Q2 | 실시간 IoT 소스 유무 → utilization 정밀도 |
| Q3 | WeRU.B 장비 예측 모델 유무 → 룰 vs AI |
| Q4 | equipment 응답 스키마 → 매핑 확정 |
