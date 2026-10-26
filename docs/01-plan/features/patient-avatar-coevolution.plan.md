# Plan: 환자 아바타 공동 진화 — AI 서버(WeRU.B) ↔ 트윈

> PDCA: Plan / 작성: 2026-06-11 / Level: Enterprise(R&D·공동개발)
> 기준: v1.6 라이브(Patient-360·0D 생체 아바타) · [Phase5 아바타](virtual-patient-avatar-phase5.plan.md) · [Phase4 GPU](organ-twin-phase4.plan.md) · [AI 연동](../integration-references.md)
> 핵심 전환: **"GPU 없음→보류" → "AI 서버 공동"**. 생리·3D 중연산은 RTX5080 보유 AI 서버가, 트윈은 오케스트레이션·환자기록 오버레이·렌더·거버넌스를 담당.

## 0. 배경 — 왜 공동인가
- 트윈 단일 VM = GPU 없음 → Pulse(소스빌드)·openCARP(GPU)·영상→메시는 트윈 단독 불가(보류였음).
- **AI 서버(WeRU.B)** = 별도 GPU 박스(RTX 5080 16GB)·524+ 의료 AI API·**FHIR R4 래핑**·MedGemma 영상·predict·RAG·reasoning ensemble·오케스트레이션 파이프라인 보유.
- → **중연산(생리엔진·3D 메시·EP)은 AI 서버, 경량 오케스트레이션·PHI 거버넌스·렌더는 트윈.** 트윈은 이미 AI 서버의 REST 클라이언트(predict·vision·RAG 라이브).
- 보고서의 하이브리드 파이프라인(**생리엔진 → 의료LLM → 3D/시계열**)을 두 시스템 분업으로 실현.

## 1. 역할 분담 (불변식 유지)
| 레이어 | 담당 | 근거 |
|--------|------|------|
| 전신 생리 연산(혈역학·전기·호흡·대사·약동) | **AI 서버**(GPU·Pulse/모델 호스팅) | 중연산·GPU 필요 |
| 심장 EP·영상→장기 메시(환자 특이형상) | **AI 서버**(openCARP·MedGemma 영상) | GPU·영상 AI 보유 |
| 생리 상태의 임상 해석·내러티브 | **AI 서버**(의료 LLM `medical/explain`·`reasoning`) | 기존 라이브 |
| 환자 기준점(Patient/{id}) + 전 차원 오버레이 | **트윈**(Patient-360) | 이미 라이브 |
| 3D 아바타 렌더(Three.js)·실시간 스트림 | **트윈**(`/organ` 박동심장 기반 확장) | 이미 라이브 |
| PHI 거버넌스(온디맨드·미저장·감사·동의·disclaimer) | **트윈**(하이브리드 PHI 단일원칙) | 트윈 책임 |
| HIS 활력 캘리브레이션·신원 크로스워크 | **트윈**(NEWS2·MRN↔DICOM) | 이미 라이브 |

## 2. 단계별 (가치 × 무의존성 순)

### A. 0D → AI 서버 생리 스트림 격상 (⚡트윈 무의존 / AI 협의 필요)
- 현 트윈 0D(Windkessel/FHN) → **AI 서버 생리 엔드포인트** 소비로 격상. 입력=비식별(나이·성·만성질환·활력), 출력=다계통 시계열(HR·BP·호흡·혈당·약물반응).
- **트윈 작업(무의존)**: AI 클라이언트에 `physiology` 메서드 추가, 0D를 폴백으로 유지(AI 미가용 시 graceful), SSE 스트림에 다계통 패널 추가.
- **AI 서버 요청**: 생리 시뮬 엔드포인트(아래 §4-R1). 미제공 시 현 0D 유지(무영향).

### B. 다장기 3D 아바타 (⚡트윈 무의존 — GPU 불요 중간단계)
- 현 박동 심장 → **폐·신장·간 추가**(0D 또는 AI 스트림 구동). **해부학 3D 에셋**(Z-Anatomy/BodyParts3D, CC BY-SA — [oss-survey](../reference-oss-survey-2026-06.md) §4, share-alike 규율) glTF로 Three.js 탑재.
- Patient-360 차원을 **아바타에 시각 오버레이**: 위험(장기별 색)·영상(해당 장기 배지)·알림(악화 장기 펄스).
- **무의존**: 클라이언트 렌더링(사용자 GPU)·에셋 정적. 라이선스 준수(수정 메시 CC BY-SA 재공개·출처).

### C. 환자 특이 형상·EP (🔬AI 서버 GPU)
- DICOM(심장 CT/MRI) → **AI 서버 영상→장기 메시**(biv-me 류) → 환자 특이 3D. 트윈은 메시 URL/좌표 소비해 렌더.
- 심장 EP(openCARP, AI 서버 GPU) → 활성화맵·ECG → 트윈 아바타에 매핑.
- **AI 서버 요청**: §4-R2·R3. 트윈은 신원 크로스워크(MRN↔DICOM)·렌더·거버넌스.

### D. 아바타 대화·내러티브 (⚡기존 확장)
- 생리 상태 + Patient-360 + 의료진 RAG 근거(X7) → AI 서버 `medical/explain`·`reasoning`으로 "이 환자 현재 상태/주의/지도" 내러티브. 아바타 옆 대화 패널. 비식별·미저장·감사.

## 3. 로드맵 (상태: 2026-06-12)
```
✅ B 다장기 3D 아바타(폐·신장 + Patient-360 오버레이) — v1.8.0 라이브
✅ A 생리 스트림 격상 — v1.8.0(동기)·v1.9.0(physiology/stream 라이브 틱)
✅ C 환자 특이 폐 메시(AI R2) — v1.11.0 라이브(organ-mesh 제출/폴링/glTF 프록시 + 아바타 GLTFLoader)
✅ D 아바타 내러티브(AI LLM 확장) — v1.10.0 라이브(/narrative·/narrative/ask)
→ A·B·C·D 전 단계 라이브. **R1(생리)+R2(형상)로 환자 특이 3D 아바타 완성.** R3(심장 EP)만 선택 잔여.
```
- 순서 근거: B는 트윈만으로 즉시 가치(현 심장 아바타의 자연 확장). A·C는 AI 서버 협의·작업 선행.

## 4. AI 서버 팀(WeRU.B) 공동 요청 (HANDOFF 등재)
- **R1 생리 시뮬 엔드포인트**: `POST /api/medical/physiology`(가칭) — body `{age,sex,conditions[],vitals{hr,sbp,...},meds[]}` → `{series:{hr[],map[],resp[],glucose[],...}, horizon, model}`. Pulse(소스빌드) 또는 자체 생리모델. GPU 박스에서 호스팅. 비식별 입력·결과 미저장 협의.
- **R2 영상→장기 메시**: 심장/흉부 DICOM → 환자 특이 3D 메시(glTF/좌표). biv-me 또는 MedGemma 파생. studyUID 입력(트윈이 Orthanc 직결 보유).
- **R3 심장 EP(선택·GPU)**: openCARP 활성화맵·합성 ECG. R2 메시 기반.
- **공통 계약**: 기존 인증(med-key+sk Bearer)·비식별 입력·결과 미저장·FHIR 래핑 선택. 트윈은 캐싱·재시도·폴백(현 predict 패턴 재사용).

## 5. 무의존 vs 공동/외부
- **트윈 무의존(즉시 착수 가능)**: B 다장기 3D 아바타 + Patient-360 오버레이(GPU 불요), A·D의 트윈측 배선(폴백 포함).
- **AI 서버 공동(협의·작업)**: R1 생리 엔드포인트, R2 메시, R3 EP.
- **잔존 외부**: 트윈 자체 GPU는 여전히 불요(연산은 AI 서버). 해부학 에셋 라이선스(법무).

## 6. 리스크·수용기준
| 리스크 | 대응 |
|--------|------|
| AI 생리 엔드포인트 미확정 | B 먼저(무의존)·A는 0D 폴백 유지(무영향) |
| 3D 에셋 CC BY-SA share-alike | 수정 메시 재공개+출처, 앱 소스 무전염, 법무 확인 |
| 환자 특이 메시 PHI(형상=식별가능?) | 온디맨드·미저장·감사·동의 게이트, 비식별 원칙 검토 |
| AI 서버 GPU 부하(추론과 경합) | 배치·캐싱·레이트리밋 협의(기존 predict 패턴) |
| 아바타 과대해석(임상 오인) | 전 출력 "참고용·임상판단 대체 아님" disclaimer 유지 |
- **공통 수용기준**: 비식별 단언·미저장·감사·동의 게이트·disclaimer·CI green·기존 157 무회귀.

## 7. 다음 단계
1. (즉시·트윈) `/pdca design patient-avatar-coevolution` — B 다장기 3D 아바타 설계(에셋·Three.js·오버레이·Patient-360 배선).
2. AI 서버 팀에 R1~R3 요청 전달(HANDOFF) → 회신 시 A·C 착수.
3. 사이클: B 구현·라이브 → A 생리 스트림(AI 확정 후) → C GPU 메시/EP → D 내러티브.

## 8. 검토 이력
- 2026-06-11: 최초 작성 — "GPU 보류"를 **AI 서버 공동 연산**으로 전환. 트윈=오케스트레이션·오버레이·렌더·거버넌스, AI 서버=생리·3D·EP 중연산. B(다장기 3D)는 트윈 무의존 즉시 착수 가능.
