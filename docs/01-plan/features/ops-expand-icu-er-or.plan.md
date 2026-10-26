# Plan: 운영 트윈 확장 — ICU / ER / OR

> PDCA Phase: Plan / 작성일: 2026-06-08 / 선행: Phase 1 운영 트윈(라이브)
> 전제: 기존 트윈 서비스·패턴(인제스트→트윈/KPI→알림→대시보드/3D) 재사용.

## 1. 목표
병상 운영 트윈을 **중환자실(ICU)·응급실(ER)·수술실(OR)** 로 확장 → 실질적 병원 운영 콕핏.

## 2. 범위 & 데이터 (HIS, 실측 엔드포인트)
| 영역 | 엔드포인트 | 트윈/지표 |
|------|-----------|-----------|
| ICU | `/api/v1/icu/beds`·`/icu/patients`·`/icu/dashboard`·`/icu/alerts/news2` | ICU 병상 트윈(facility 확장) + ICU 점유율 + **NEWS2 경보** |
| ER | `/api/v1/emergency/queue`·`/stats`·`/analytics` | ER 대기시간·대기열·중증도 KPI + **ER What-if DES**(이미 구현됨) 캘리브레이션 |
| OR | `/api/v1/surgery/rooms`·`/schedule` | OR 트윈(facility) + 가동률·turnover KPI |

## 3. 선행 차단 (Open Q — 권한)
⚠️ **현재 ICU/ER/OR 전 엔드포인트 403**(서비스계정 `READ`=PATIENT_VIEW+DASHBOARD_VIEW만). equipment 때와 동일 → **HIS가 ICU/ER/OR 조회 권한을 READ 세트(또는 트윈 계정)에 추가**해야 함. 권한 + 응답 스키마 확보 후 구현.

## 4. 구현 계획 (권한 후)
- `ingest/`: ICU 병상·OR 룸 → facility 트윈(model `icu-bed.v1`/`or-room.v1`), ER/ICU 지표 적재.
- `kpi/ops` 확장: `icu_occupancy`, `er_avg_wait`, `er_queue`, `or_utilization`.
- `alerts.py` 확장: NEWS2 고위험, ER 장시간 대기, OR 지연.
- 대시보드/3D: ICU·OR 층/구역 추가, ER 상태 패널.
- DES: ER 데이터로 `er_staffing` 시나리오 캘리브레이션 연결.

## 5. 리스크
- 권한 미부여 시 진행 불가(선행).
- 응답 스키마 미지(403) → 권한 후 방어적 매핑(Phase 2/3 패턴).
- ICU/ER는 PHI 포함 가능 → 하이브리드 원칙(파생지표 저장, 상세 온디맨드) 적용.

## 6. 다음
1. HIS에 ICU/ER/OR 읽기 권한 요청(아래) → 스키마 회신
2. 권한 확보 후 `/pdca design` → 구현 → 분석 → 보고

## 7. 구현 정합 (Do 반영 — Plan 대비 변경)
- ICU/OR은 `facility` 확장이 아니라 **전용 twin_type `icu_bed`/`or_room`** (KPI/3D 분리 명확, bed_occupancy 오염 방지).
- ICU/ER/OR 집계·NEWS2고위험은 **단일 `ops-summary`(ops.v1) 트윈**으로(KPI·알림 소스).
- ER 알림은 "장시간 대기/OR 지연" → **중증도 기반 `ER LEVEL_1 최우선`**(avgWait 신뢰도 낮아 우월). NEWS2 고위험 별도.
- ER What-if는 `er_staffing` DES에 **emergency analytics/stats 캘리브레이션** 연결.
- 권한 확보(9 GET 200) 후 Plan→Do 직접 진행(별도 design 문서 생략). 갭분석 94%(달성).
