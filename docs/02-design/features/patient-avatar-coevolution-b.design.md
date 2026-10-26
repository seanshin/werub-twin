# Design: 환자 아바타 공동 진화 — B단계 (다장기 3D 아바타 + Patient-360 오버레이)

> PDCA: Design / 작성: 2026-06-11 · Plan: [patient-avatar-coevolution](../../01-plan/features/patient-avatar-coevolution.plan.md) §2-B
> 범위: **B단계만** (트윈 무의존·GPU 불요). A(AI 생리)·C(메시/EP)·D(내러티브)는 AI 서버 R1~R3 회신 후 별도.
> 불변식: 무영향 · 하이브리드 PHI(온디맨드·미저장·감사) · 검증 우선(0D PoC disclaimer) · 단일 VM·GPU없음·**클라이언트 렌더(사용자 GPU)** · CI green.

## 0. 현황 (실측 앵커)
| 기반 | 위치 | B 활용 |
|------|------|--------|
| 박동 심장 아바타(torso capsule + heart icosahedron, HR 박동·MAP 색) | `twin-web/app/organ/page.tsx:17` `HeartAvatar` | **다장기로 일반화**(폐·신장 추가) |
| 0D 모델 4종(cardiovascular·cardiac_ap·respiratory·renal_pk) + `/simulations/organ` | `routers/simulations.py`·`sim/organ.py` | 장기별 상태 산출 |
| ICU 생체 트윈(`/organ/icu`·`/organ/ward/{pid}` 실활력 캘리브, spo2 포함) | `routers/organ.py` | 폐(RR·SpO2)·심장(HR·SBP) 구동 |
| Patient-360(`/patients/{id}/overview` 전 차원 조인) | `routers/patients.py:349` | 오버레이 데이터 원천 |
| 위험 투영(ASCVD·eGFR·CKD stage)·영상 카운트·활성 알림 | overview 내 | 장기별 위험·영상·알림 오버레이 |
| SSE 스트림(`/organ/stream`)·감사(`PHI_ACCESS`) | `routers/organ.py`·`audit.py` | 라이브·온디맨드 감사 |

### 0.1 설계 원칙 (B = 트윈 무의존)
- **절차적 장기 메시**(primitive: 심장=icosahedron, 폐=capsule×2, 신장=sphere 변형×2) — **GPU 불요·라이선스 무관**. 해부학 정밀 glTF(Z-Anatomy CC BY-SA)·환자 특이 메시(AI R2)는 **후속 시각 격상**(별도, 라이선스/AI 회신 후).
- **클라이언트 렌더**: Three.js, 사용자 브라우저 GPU. 서버는 장기 상태(숫자)만 제공.
- **오버레이 = 기존 Patient-360 파생**(위험·영상·알림) — 추가 PHI 접근 없음, 온디맨드·미저장·감사.

## 1. 백엔드 — 아바타 상태 집계 API

### 1.1 `GET /api/v1/patients/{patient_id}/avatar?vitals=false` (신규, patients 라우터)
환자 한 명의 **장기별 상태 + 오버레이**. 온디맨드·미저장·감사(`PHI_ACCESS … endpoint=avatar`).
**Base(기본) = Patient-360 overview만 사용 → 추가 PHI 접근 0** (F1/F2 수정). 활력 enrich는 `?vitals=true` 명시 옵트인.
```json
{
  "data": {
    "patientRef": "Patient/{id}",
    "organs": {
      "heart":  { "risk": "high", "ascvd10yrPct": 20, "ascvdCategory": "high",
                  "beatBpm": 88, "alert": false },        // beatBpm: vitals enrich 시만, 아니면 기본 70
      "lungs":  { "risk": null, "spo2": null, "rr": null, "alert": false },  // base=중립, vitals=true 시 채움
      "kidney": { "risk": "medium", "egfr": 55, "ckdStage": "G3a", "alert": false }
    },
    "overlays": {
      "alerts":  [ { "organ": "torso", "severity": "high", "type": "patient_high_risk" } ],
      "imagingCount": 2                                   // overview 카운트(per-organ 매핑 아님 — C단계로 연기)
    }
  },
  "meta": { "source": "Patient-360 overview 파생", "vitalsEnriched": false, "stored": false,
            "disclaimer": "0D 파생 시각화 · 임상 판단 대체 아님" }
}
```
- **장기 상태 도출 (base — overview riskProjection만)**:
  - **heart**: risk=ASCVD category, ascvd10yrPct (overview ✓). beatBpm=기본 70(vitals 미enrich 시).
  - **kidney**: eGFR→CKD stage, risk=CKD 등급 (overview ✓).
  - **lungs**: overview에 호흡 신호 없음 → **base는 중립(risk=null)**. `?vitals=true` 시에만 채움.
- **활력 enrich (`?vitals=true` — 명시 옵트인, F2)**: 기존 `/organ/ward/{pid}`·`/organ/icu` 활용(HIS `twin_vitals`, **동의 게이트**). HR→heart.beatBpm, RR·SpO2→lungs. **동의 없음(`consent_required`)·활력 미보유 → 중립 유지·`meta.vitalsEnriched=false`+사유**(숨김 금지). 추가 감사(`PHI_ACCESS … endpoint=avatar-vitals`).
- **오버레이 (F3/F4)**:
  - **알림**: overview.alerts에서 **`{type, severity, organ}`만 추출** — `message`·`target`·`patientRef` **드롭**(PHI 차단, 테스트 단언). 매핑: `icu_news2`→heart, `patient_high_risk`·`patient_risk_deteriorating`→**torso**(전신 위험, 장기 특정 아님), 그 외(device·bed·er·audit_anomaly·forecast)→**미표시**(환자-장기 무관).
  - **영상**: overview의 **카운트만**(torso 배지). per-organ modality/bodyPart 매핑은 신뢰 가능한 bodyPart·AI R2 메시 확보 후 **C단계로 연기**(오표시 금지).
- **비PHI**: 식별자 없는 파생 수치·등급·카운트만. 임상 텍스트·환자명·알림 message 없음.

### 1.2 적응 가드·미보유 처리
- 활력 미보유/비동의: heart beatBpm=기본 70, lungs 중립 회색, kidney는 eGFR 있으면 표시. **"데이터 없음" 중립 표기(숨김 금지)**.
- 소아 등 적응 미적용: overview riskProjection이 risk=null→장기 회색+"적응 외" 배지(기존 적응 매트릭스 경유).

## 2. 프론트엔드 — 재사용 `PatientAvatar` 컴포넌트

### 2.1 `twin-web/components/PatientAvatar.tsx` (신규)
- **Props**: `organs`(상태)·`overlays`·**`meshUrl?`(옵션 — 있으면 glTF 로드, 없으면 절차적. C단계 R2 훅을 B에서 미리 수용)**. Three.js 절차적 장기:
  - torso(반투명 capsule, 기존 유지) · heart(icosahedron, HR 박동·MAP 색 — 기존 로직 이식)
  - **lungs**(capsule×2 좌우, RR로 확장/수축 애니메이션·SpO2 색) · **kidney**(sphere 변형×2 하부, eGFR 색·CKD 등급 펄스)
- **오버레이 시각화**:
  - 위험: 장기 색(high 적·medium 주황·low 정상·null 회색)
  - 영상: 해당 장기에 작은 배지 마커(🩻)
  - 알림: 해당 장기 외곽 펄스(emissive 점멸)
- 클릭/호버: 장기별 수치 툴팁(HR·MAP·RR·SpO2·eGFR). 접근성: 숫자 패널 병기(3D 못 보는 환경 폴백).
- 성능: 단일 `requestAnimationFrame` 루프, dispose 정리(기존 패턴). 모바일 픽셀비 캡.

### 2.2 배치
- **Patient-360(`/patient/{id}`)**: SBAR/위험 카드 옆에 **환자 아바타 카드** 추가(`/avatar` 소비) — "환자기록 중첩 아바타"의 정주소.
- **`/organ`**: 기존 모델 플레이그라운드 유지. ~~HeartAvatar→PatientAvatar 교체~~ → **의도적 연기**(구현 후 판단): `/organ`은 **모델별 슬라이더 중심**(cardiovascular/cardiac_ap/respiratory/renal_pk 개별 조작)이라 환자 중심 `PatientAvatar`(organs+overlays 필요)와 정합 낮음. PatientAvatar는 **환자 중심 `/patient/{id}`** 에만 배치(정주소). `/organ` HeartAvatar는 모델 플레이그라운드 전용으로 유지.

### 2.3 라이브(선택)
- 기존 `/organ/stream` SSE로 심장 박동 위상 실시간(이미 구현). 폐 호흡 위상은 RR 기반 클라이언트 애니메이션(추가 SSE 불요).

## 3. 설정 (config.py)
```python
avatar_enabled: bool = True            # AVATAR_ENABLED
```
- (최소) 장기 상태는 기존 위험·활력 데이터에서 파생 — 신규 임계 거의 불요. 색 임계는 프론트 상수.

## 4. 구현 순서 (Do 체크리스트)
1. 백엔드 `GET /patients/{id}/avatar` 집계(Patient-360 재사용·장기 도출·오버레이 매핑·감사) + 테스트(비PHI·미보유 중립·적응 외)
2. 프론트 `PatientAvatar.tsx`(절차적 다장기·오버레이·툴팁·폴백 패널)
3. `/patient/{id}` 아바타 카드 배치 · `/organ` HeartAvatar→PatientAvatar 교체
4. 빌드·테스트·배포·라이브 검증

## 5. 파일 변경 (실경로)
| 파일 | 변경 |
|------|------|
| `services/twin/twin/routers/patients.py` | `GET /{id}/avatar`(base overview) + `?vitals=true` enrich(동의게이트·감사) |
| `services/twin/twin/config.py` | `avatar_enabled` (pydantic settings, env `AVATAR_ENABLED`) |
| `services/twin-web/components/PatientAvatar.tsx` | 신규(다장기 Three.js·`meshUrl?` prop) |
| `services/twin-web/app/patient/[id]/page.tsx` | 아바타 카드(`/avatar` 소비) |
| `services/twin-web/app/organ/page.tsx` | HeartAvatar→PatientAvatar 교체 |
| `services/twin/tests/test_avatar.py` | 신규 |

## 6. 테스트 계획 (sqlite+fakeredis)
- `/avatar` base: heart(ASCVD)·kidney(eGFR→CKD) 도출, lungs base 중립(null)·소아 적응 외 risk null.
- **비PHI 단언(F4)**: 응답에 알림 `message`·`target`·`patientRef`·임상텍스트 **부재**. 알림 오버레이는 `{type,severity,organ}`만.
- 오버레이 매핑(F3): `icu_news2`→heart·`patient_high_risk`→torso·device/bed/audit_anomaly→미표시.
- 영상=카운트만(per-organ 미매핑). 감사 로그(`endpoint=avatar`).
- `?vitals=true`: enrich 동작 + **동의 없음 시 중립·`vitalsEnriched=false`** + 추가 감사(`endpoint=avatar-vitals`). (vitals·동의는 mock)
- 기존 157건 무회귀. (프론트는 `next build` 타입 검증)

## 7. 리스크
| 리스크 | 대응 |
|--------|------|
| 절차적 장기=비해부학적(시각 단순) | B는 개념·상태 시각화 목적. 해부학 glTF(Z-Anatomy)·환자 특이 메시(AI R2)는 후속 격상 — 설계에 명시 |
| 아바타 과대해석(임상 오인) | 전 화면 "0D 파생 시각화·임상 판단 대체 아님" disclaimer·위험은 기존 검증 모델 기반만 |
| 활력 미보유 환자 빈 아바타 | 중립 회색+"데이터 없음" 정직 표기(숨김 금지) |
| 3D 성능(저사양·모바일) | 절차적 경량 메시·단일 RAF·픽셀비 캡·숫자 패널 폴백 |
| 영상=장기 매핑 부정확(bodyPart 불명) | 매핑 불명은 미표시(오표시 금지) |
- 공통: 비PHI 단언·온디맨드·미저장·감사·CI green·무회귀.

## 8. A·C·D 연계 지점 (후속 격상 훅)
- **A(AI 생리 R1)**: `/avatar`의 장기 상태 도출을 0D→AI `physiology` series로 교체(폴백 유지). 컴포넌트 무변경(상태 인터페이스 동일).
- **C(AI 메시 R2/R3)**: 절차적 메시→환자 특이 glTF URL 교체(컴포넌트가 mesh_url 옵션 수용하도록 설계).
- **D(내러티브)**: 아바타 카드에 AI `medical/explain` 내러티브 패널 추가.
- → B의 인터페이스(`organs`·`overlays`·옵션 `meshUrl`)를 A/C/D가 채우는 구조로 설계해 **재작업 최소화**.

## 9. 검증 이력
- 2026-06-11: design-validator **pass-with-notes(82%)** → F1·F2(critical) 반영: imaging은 overview 카운트만(per-organ 매핑 C단계 연기)·lungs는 base 중립+`?vitals=true` 동의게이트 enrich로 분리(base=overview만, 추가 PHI 접근 0). F3 알림 매핑 정정(patient_high_risk→torso, 호흡알림 제거, device/audit 미표시). F4 알림 `message`/`target` 드롭 명시+테스트. F5 실경로·F6 env 반영. §2.1 `meshUrl?` prop으로 C단계 훅 B에서 선수용.

## 10. 다음 단계
1. `/pdca do patient-avatar-coevolution-b` — §4 순서.
2. 라이브 배포 후 분석·보고서.
