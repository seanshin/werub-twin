# Gap Analysis: patient-avatar-coevolution B단계 — 다장기 3D 아바타 + Patient-360 오버레이

> PDCA Check / 분석일: 2026-06-11 / gap-detector
> Design: [b.design](../02-design/features/patient-avatar-coevolution-b.design.md) · 구현: 커밋·라이브
> **Match Rate: 95%** — must-fix 0, 검증 6건(F1~F6) 전부 코드+테스트, 163/163.

## 섹션별 판정 (요약)
| 영역 | 판정 |
|---|:---:|
| `GET /avatar` base=overview 위험만(추가 PHI 0)·heart ASCVD·kidney CKD·lungs 중립 | ✅ Match |
| `?vitals=true` enrich·동의게이트(consent_required 정직)·avatar-vitals 감사 | ✅ Match |
| 오버레이 F4(message/target 드롭·{organ,severity,type}만)·F3(patient_high_risk→torso) | ✅ Match |
| imaging 카운트만(F1)·적응 외 회색(F2) | ✅ Match |
| PatientAvatar 절차적 다장기·위험색·알림펄스·`meshUrl?` C훅·숫자 폴백 | ✅ Match |
| 환자 페이지 아바타 카드·활력 토글·config 404 게이트 | ✅ Match |
| `/organ` HeartAvatar→PatientAvatar 교체 | 🔵 의도적 연기(설계 정정) |
| A/C/D 격상 훅(organs/overlays/meshUrl) | ✅ 무손상 |

## 검증 6건 코드+테스트 확인
- F1 imaging=카운트만 / F2 lungs base 중립+`?vitals` 동의게이트 / F3 알림 매핑(torso·호흡알림 없음·device/audit 미표시) / F4 message·target 드롭(테스트 단언) / F5 실경로 / F6 config·env. `meshUrl?` C훅 컴포넌트 수용.

## 갭 목록
- 🔴 must-fix: **없음**
- 🔵 의도적 연기: `/organ` HeartAvatar 교체 — `/organ`은 모델별 슬라이더 플레이그라운드(환자 중심 아님)라 PatientAvatar와 정합 낮음. PatientAvatar는 환자 중심 `/patient/{id}` 정주소에만 배치. **설계 §2.2 정정 반영**.
- 🟢 설계 초과(정직 강화): `meta.vitalsReason`(동의/미보유 사유)·lungs SpO2→risk 임계(<90 high/<94 medium) — 코드가 정본, 무회귀.

## 라이브 검증 (2026-06-11)
- base: 심장 high(ASCVD 27.8%)·신장 low(eGFR 83·G2)·폐 중립 · `patient_high_risk`→torso · imagingCount 1 · **비PHI 단언 통과(message/target 부재)** · vitals=true→consent_required(정직).

## A/C/D 격상 훅 (무손상)
- A(AI 생리): organ 상태 인터페이스가 swap point — 0D→AI series 교체에 컴포넌트 무변경.
- C(AI 메시 R2): `meshUrl?` prop 수용·절차적 폴백·meshUrl 키 재마운트.
- D(내러티브): 아바타 카드 슬롯 인접 패널 준비.

## 결론
B단계 설계-구현 충실 일치(95%). 검증 6건 전부 코드+테스트, 비PHI·동의게이트·정직한 데이터 부재·A/C/D 훅 충족, 163/163. **≥90% → report 가능.** `/organ` 교체는 의도적 연기(설계 정정), AI R1/R2 도착 시 A/C 격상.
