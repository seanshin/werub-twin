# 논문 8 — 소화기 출혈

> [← 색인](00-index.md) · 정본: [clinical-algorithm-spec §8](../../02-design/clinical-algorithm-spec.md)

---

## 8.1 Glasgow-Blatchford Score (GBS) — 상부위장관 출혈 위험

### 초록
GBS는 상부위장관 출혈 환자에서 병원 기반 개입(내시경 치료·수혈·수술) 또는 사망 위험을 내시경 없이
검사·활력·병력만으로 계층화하는 표준 도구다. 0–1점 저위험군은 외래 관리가 가능함이 다기관
국제 연구로 검증되었다.

### 배경 및 임상적 근거
상부위장관 출혈의 초기 처분(외래 대 입원·내시경 시기)은 자원과 예후에 직결된다. GBS는 내시경 소견을
요구하는 Rockall과 달리 **입원 전 시점에 산출 가능**하며, 개입 필요 예측에서 우수한 성능이 반복
검증되었다(Stanley BMJ 2017, 6개국 3,012명 — AUROC 0.86, 개입/사망 예측서 AIMS65·Rockall 대비 우월).

### 방법 — 수식 및 변수 정의
가산 점수(최대 23점):

| 항목 | 밴드 | 점수 |
|---|---|---|
| 혈중 요소(mmol/L) | 6.5–7.9 / 8.0–9.9 / 10.0–24.9 / ≥25 | 2 / 3 / 4 / 6 |
| 혈색소 — 남(g/dL) | 12.0–12.9 / 10.0–11.9 / <10.0 | 1 / 3 / 6 |
| 혈색소 — 여(g/dL) | 10.0–11.9 / <10.0 | 1 / 6 |
| 수축기혈압(mmHg) | 100–109 / 90–99 / <90 | 1 / 2 / 3 |
| 맥박 ≥100/분 | — | 1 |
| 흑색변 | — | 1 |
| 실신 | — | 2 |
| 간질환 병력 | — | 2 |
| 심부전 | — | 2 |

※ 한국 검사 BUN(mg/dL)은 urea(mmol/L) = BUN × 0.357 환산.

### 임상 해석 및 활용
- **0–1점 저위험**: 외래 관리 가능(입원·내시경 불요 가능성 높음 — Stanley 2017·NICE CG141).
- **중간(2–6)**: 입원 평가·내시경 시기 임상 판단.
- **고위험(≥7)**: 조기 내시경·수혈 등 개입 가능성 높음.

### 트윈 구현
`twin/risk/gi_bleed.py::glasgow_blatchford` · `/api/v1/patients/{id}/gi-bleed-risk`.
검사(BUN·Hb — HbA1c/적혈구지수 오염 배제 매칭)·활력(SBP/맥박·동의 게이트)·문제목록(간질환·심부전·
흑색변·실신 자동감지) 자동 소싱 + 임상 오버라이드. 성별 미상은 미산출(Hb 밴드 성별특이·침묵 폴백 금지).
결측 임상항목은 0 처리 → 과소평가 방향을 missingInputs/disclaimer로 표면화.

### 참고문헌
1. Blatchford O, Murray WR, Blatchford M. A risk score to predict need for treatment for
   upper-gastrointestinal haemorrhage. *Lancet* 2000;356:1318-21.
   [PubMed 검색](https://pubmed.ncbi.nlm.nih.gov/?term=Blatchford+risk+score+upper+gastrointestinal+haemorrhage+Lancet+2000)
2. Stanley AJ, et al. Comparison of risk scoring systems for patients presenting with upper
   gastrointestinal bleeding: international multicentre prospective study. *BMJ* 2017;356:i6432.
   [BMJ](https://www.bmj.com/content/356/bmj.i6432)
3. NICE CG141. Acute upper gastrointestinal bleeding in over 16s: management.
   [NICE](https://www.nice.org.uk/guidance/cg141)
