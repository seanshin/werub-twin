# Plan: Phase 2 — 의료기기/장비 디지털 트윈

> PDCA Phase: **Plan** / Level: Enterprise / 작성일: 2026-06-08
> 선행: [Phase 1 운영 트윈](../../03-analysis/phase1-ops-twin.analysis.md) 완료(94%, 라이브) · [ADR-001 분리형](../../02-design/ADR-001-separate-twin-service.md)
> 전제: Phase 1 트윈 서비스(분리형, HIS 소비, Docker Compose, 무영향)를 **확장**한다. 신규 레포/인프라 없음.

---

## 1. 목표 (Vision)

병원 의료기기/장비를 디지털 트윈으로 모델링하여 **예지보전(PdM)·정비 스케줄 최적화·가동률 가시화**를 제공. 비계획 다운타임을 줄이고 정비를 선제적으로.

- 트윈 타입: `device` (Phase 1 `facility`에 이어 2번째 버티컬)
- 핵심 가치(GAP): [HIS 검증 G3](../his-data-verification.md) "기기 트윈(P2, equipment+예지보전)"

## 2. 문제 & KPI

| 문제 | KPI(후보) |
|------|-----------|
| 기기 비계획 다운타임 | 비계획 다운타임 시간 ↓ |
| 정비 시점 놓침 | 점검 기한 준수율 ↑, 기한초과 건수 ↓ |
| 고장 사전 인지 부족 | PdM 위험 적중률, 잔여수명(RUL) 예측 오차 |
| 가동률 파악 | 기기 가동률(uptime) |

## 3. 데이터 소스 (HIS equipment 모듈 — 실측)

Phase 1에서 확인된 엔드포인트(모두 GET):
- `/api/v1/equipment` (목록/상태), `/equipment/stats`, `/equipment/inspections-due`, `/equipment/maintenance-logs`, `/equipment/{id}/status`, `/equipment/{id}/maintenance`, `/equipment/{id}/parts`

> ⚠️ **선행 조건(Q1)**: 현재 트윈 서비스계정(role=READ=PATIENT_VIEW+DASHBOARD_VIEW)으로 equipment 호출 시 **403**. → HIS팀에 **EQUIPMENT_VIEW 권한을 READ 세트(또는 트윈 계정)에 추가** 요청 필요. (Phase 1 HIS CLI가 안내한 절차와 동일)

## 4. 범위 (Scope)

### In (Phase 2)
- `device` 트윈 레지스트리 + 상태 시계열 (Phase 1 트윈코어 재사용)
- equipment 인제스트 (상태·정비이력·점검기한 → device 트윈 상태, 폴링)
- **PdM 위험도(룰 기반 1차)**: 점검 기한초과 / 정비주기 경과 / 고장이력 빈도 → risk score
- 정비 스케줄 What-if (선택): 점검 주기 변경 시 기한초과·다운타임 영향
- 기기 가동률·점검현황 KPI (`/api/v1/kpi/devices`)

### Out (차기)
- 실시간 IoT 텔레메트리(MQTT/OPC-UA) — 소스 미확인 → 별도(Q2)
- ML 기반 RUL 예측 — 학습데이터/모델 확보 후 (Q3)

## 5. 아키텍처 방향 (Phase 1 확장)

```
HIS equipment(REST) ──ingest──▶ device 트윈(레지스트리/상태) ──▶ PdM 위험·KPI
                                         └─(선택) AI 예측/스케줄 What-if
```
- 신규 코드: `ingest/equipment_ingest.py`, `routers/devices`(또는 twins 확장), PdM 룰 `risk/pdm.py`, device KPI.
- Twin 모델 재사용: `twin_type="device"`, `current_state`={상태, 마지막정비, 점검기한, riskScore...}.
- AI: WeRU.B에 **장비 고장 예측 모델 존재 여부 미확인(Q3)** → 1차는 룰 기반, 모델 있으면 ai-client 연동.

## 6. 리스크

| 리스크 | 대응 |
|--------|------|
| equipment 권한 403 | Q1 — HIS 권한 추가 선행 |
| 실시간 IoT 소스 부재 | 상태 폴링으로 시작, IoT는 차기 |
| AI 장비모델 부재 가능 | 룰 기반 PdM으로 가치 우선 확보 |
| 정비이력 데이터 희소 | 룰 임계값 보수적 설정 + 점검기한 중심 |

## 7. 선행 확인 (Open Questions)

| # | 항목 | 영향 |
|---|------|------|
| Q1 | HIS 서비스계정에 **EQUIPMENT_VIEW 권한 추가** | 인제스트 가능 여부(현재 403) |
| Q2 | 의료기기 **실시간 IoT 텔레메트리** 소스 유무(MQTT/OPC-UA) | 실시간 vs 폴링 |
| Q3 | WeRU.B AI에 **장비 고장/RUL 예측 모델** 존재 여부 | AI 연동 vs 룰 기반 |
| Q4 | equipment 응답 스키마(상태/정비/점검 필드) | 인제스트 매핑 |

## 8. 다음 단계

1. 본 Plan 검토
2. **Q1(equipment 권한) HIS팀 요청** — 선행 차단 해소
3. equipment 스키마 확인 → `/pdca design device-twin-phase2`
4. 구현(인제스트 + PdM 룰 + KPI) → 분석 → 보고

> Phase 1과 동일 원칙: 기존 시스템 소비·다른 서비스 무영향·단일 VM right-size.
