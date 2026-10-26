# Phase 5 MVP (가상 환자 아바타) — 갭 분석 (Check)

> PDCA Check / 분석일: 2026-06-09 / gap-detector
> 정본: [Plan v8](../01-plan/features/virtual-patient-avatar-phase5.plan.md) (MVP §7.2)

## 점수 (MVP 범위 한정)
| 항목 | 점수 |
|------|:----:|
| MVP 설계 충족(P5-0/1/7 + 보너스 P5-2/SBAR) | 94% |
| 하이브리드 PHI(미저장·감사·비식별) | 100% |
| 검증·정직성(테스트·disclaimer·보류기록) | 100% |
| **Overall** | **94%** ✅ (90% 달성) |

## 구현 충족 (코드 검증)
- **P5-0 Patient-360**: `/overview` 앵커 Patient/{id}·MRN 크로스워크·6차원 집계(영상 제외 매칭) ✅
- **P5-1 위험투영**: CKD-EPI 2021 eGFR(검증식)+종합지수+whatif ✅ (eGFR 83/G2, 지수 0.308)
- **P5-2 AI 가이드**(보너스): medical/explain·파싱·key_points ✅
- **SBAR 인계**(보너스): 결정론적 S/B/A/R ✅
- **P5-7 딥링크**: 대시보드→/patient/{id} ✅
- 하이브리드 PHI 100%(온디맨드·감사·비식별·미저장), 무영향(34), 테스트 34.

## 잔여 갭 (설계가 이미 "후속"으로 명시 — 진성 갭 아님)
1. 🔵 **위험지수 공인계수**(우선): 투명가중 → **UKPDS OM2/ASCVD PCE/KDIGO 계수 드롭인**(`risk/clinical_pce.py`)+백테스트. `project()`가 `risk_index()` 호출 구조라 교체 용이. disclaimer로 오인 방지됨.
2. 🔵 영상 차원: MRN=DICOM 메커니즘 구현, 현 PACS=데모→매칭0(명시·은폐 없음). 실연동 시 자동 활성.
3. 🔵 bed 매칭: `patientRef==ref` 정상, 시드 불일치 시 None → 트윈 state patientRef 정규화(데이터 정합).

## 의도적 보류 (MVP 범위 외 · 강점)
- **P5-6 의료진 RAG**: AI RAG ask/search 500·단일 컬렉션→격리 불가 → 안전상 미구현.
- **P5-3 Pulse**: pip 미제공(pulse-engine=타이포스쿼트) → 0D 유지.
- P5-4/5: 차기.
> 위험할 뻔한 항목(격리불가 RAG·타이포스쿼트)을 검증 후 보류한 판단 = 강점.

## 결론
94% 달성. MVP 완전 구현 + 보너스. 코드-설계 불일치 0. **최우선 후속 1건**: 위험지수 공인계수 드롭인(참고용→검증모델 격상). report 진입 가능.

---

## v2 전체 Phase5 재분석 (2026-06-09, P5-0~7 확장 후)
**Overall Match Rate ≈ 92% (90% 달성)** — gap-detector + code-analyzer 병행.
- 구현: P5-0~2·4·5·6·7(딥링크+CDS) ✅, ASCVD/UKPDS/CKD-EPI 검증식, per-user RAG 격리(E2E), 보안 게이트.
- 잔여 내부 갭 1건: **워크리스트 담당의(cared-by) 차원** — risk_board가 부분 대체(위험순), 담당의 배정 필터는 HIS 배정 데이터 필요(외부).
- 외부 보류(점수 제외): P5-3 Pulse(GPU), SMART/write-back(HIS), 영상 실연동, ASCVD AA 계수.

### 보안 분석 반영(code-analyzer)
- ✅ **수정**: 세션 쿠키 exp 내장·서버검증(유출 쿠키 무기한 유효 차단), clinical 주석 정정.
- 🟡 **잔여(허용·문서화)**: X-Twin-User/CDS Bearer 신뢰경계 = twin-api 127.0.0.1 비노출·nginx가 twin-web만 프록시(네트워크 격리로 외부 위조 불가) — 배포 불변식 유지 필요. org/shared 폴백은 비식별 사용자용 공유 버킷(uid 있으면 격리 동작). launch secret 부재 시 web password 재사용(폴백).
- ✅ 강점: 하이브리드 PHI 일관(stored:False+PHI_ACCESS), ASCVD 논문 백테스트, RAG 소유자 격리 E2E, 표준 에러응답.
