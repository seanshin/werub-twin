# 논문 9 — 급성 췌장염

> [← 색인](00-index.md) · 정본: [clinical-algorithm-spec §8.2](../../02-design/clinical-algorithm-spec.md)

---

## 9.1 BISAP — 급성 췌장염 조기 사망위험

### 초록
BISAP(Bedside Index for Severity in Acute Pancreatitis)은 급성 췌장염 입원 24시간 내의 5개
임상·검사 인자로 조기 사망 위험을 계층화한다. 약 18,000례에서 유도되고 별도 18,000례에서
검증된(AUC 0.82) 대규모 근거의 침상 지표다.

### 배경 및 임상적 근거
급성 췌장염의 중증화(장기부전·괴사)는 조기 식별 시 집중 수액·모니터링으로 예후를 바꿀 수 있다.
기존 Ranson(48시간 소요)·APACHE II(항목 과다) 대비 BISAP은 **24시간 내·5항목**으로 산출 가능해
조기 처분(일반병동 대 집중관찰)에 적합하다.

### 방법 — 수식 및 변수 정의
각 1점(최대 5점) — 입원 24시간 내 값:

| 약어 | 항목 |
|---|---|
| B — BUN | 혈중요소질소 >25 mg/dL |
| I — Impaired mental status | 의식변화(GCS<15 — 지남력장애·기면·혼미 포함) |
| S — SIRS | 전신염증반응증후군 기준 ≥2 |
| A — Age | 연령 >60 |
| P — Pleural effusion | 흉수(영상) |

SIRS 기준(ACCP/SCCM): 체온 <36 또는 >38℃ · 맥박 >90 · 호흡수 >20(또는 PaCO₂<32 mmHg) ·
WBC <4 또는 >12 ×10³/µL(또는 밴드형 >10%).

### 임상 해석 및 활용
- **<2점 저위험**: 사망 <1% — 표준 관리·경과 관찰.
- **≥3점**: 사망 5–20% — 집중 모니터링·ICU 평가·적극 수액과 장기부전 감시.

### 트윈 구현
`twin/risk/pancreatitis.py::bisap` · `/api/v1/patients/{id}/pancreatitis-risk`.
BUN·WBC(요 백혈구 에스터라제 오염 배제 매칭)·활력 3항목(SIRS·동의 게이트)·의식(HIS GCS/ACVPU
SMART 소싱) 자동 + 흉수(영상)/SIRS 직접판정 임상 오버라이드. 결측 항목은 0 처리 → 과소평가
방향을 missingInputs·SIRS 평가항목수로 표면화.

### 참고문헌
1. Wu BU, Johannes RS, Sun X, Tabak Y, Conwell DL, Banks PA. The early prediction of mortality
   in acute pancreatitis: a large population-based study. *Gut* 2008;57:1698-703.
   [PubMed 검색](https://pubmed.ncbi.nlm.nih.gov/?term=Wu+early+prediction+mortality+acute+pancreatitis+Gut+2008)
2. Bone RC, et al. ACCP/SCCM Consensus Conference: definitions for sepsis and organ failure
   (SIRS 기준). *Chest* 1992;101:1644-55.
   [PubMed 검색](https://pubmed.ncbi.nlm.nih.gov/?term=Bone+1992+Chest+ACCP+SCCM+sepsis+definitions)
