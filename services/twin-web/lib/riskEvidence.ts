// 위험 점수 근거 카탈로그 — 각 수치의 계산식(변수·가점)·해석(밴드)·적용/한계·권위 출처(논문 링크)·
// worked example 추적(인라인 근거). 정본: docs/02-design/clinical-algorithm-spec.md · 수치는 전부
// twin/risk/*.py 전사값과 동일(날조 금지·상충 시 코드/원 논문 우선). 카드의 <EvidenceDetails>가 참조.
// URL 정책: 검증된 직링크(DOI/저널/공식) 우선, 그 외 논문은 PubMed 검색 링크(추측 URL 금지).

export interface EvidenceRef {
  label: string;   // 완전 인용(저자. 저널 연도;권:쪽 / 기관·지침)
  url?: string;    // 검증된 직링크 또는 PubMed 검색 링크
}

export interface Evidence {
  title: string;      // 점수명
  formula: string;    // 계산식/규칙 요약(한 줄)
  items?: string[];   // 변수·가점 상세(행 단위)
  interp: string;     // 해석 요약(한 줄)
  bands?: string[];   // 밴드/등급/사망률 상세(행 단위)
  worked?: string;    // worked example(재현 검증값 — 테스트 회귀 고정)
  apply?: string;     // 적용 대상 · fail-safe · 한계
  source: string;     // 축약 출처(저자·저널·연도 — 기존 호환)
  refs?: EvidenceRef[]; // 주요 논문·근거 링크
}

const pubmed = (q: string) => `https://pubmed.ncbi.nlm.nih.gov/?term=${encodeURIComponent(q)}`;

export const EVIDENCE: Record<string, Evidence> = {
  // ── 심방세동 ─────────────────────────────────────────────────────────
  cha2ds2vasc: {
    title: "CHA₂DS₂-VASc (뇌졸중 위험)",
    formula: "가점 합(max 9) — 비성별 인자 점수로 항응고 권고 판정",
    items: [
      "울혈성 심부전(C) +1 · 고혈압(H) +1 · 당뇨(D) +1 · 혈관질환(V) +1 · 여성(Sc) +1",
      "나이(A): 65–74세 +1 · ≥75세 +2",
      "뇌졸중/TIA/전신색전 병력(S₂) +2",
    ],
    interp: "비성별 위험인자 ≥2 → 항응고 권장 · =1 → 고려 · =0 → 불필요(ESC 2020).",
    bands: [
      "≥2(비성별): 항응고 권장 — 금기 없으면 DOAC 우선(ESC 2020 Class I)",
      "=1(비성별): 항응고 고려(개별 위험/선호 반영, Class IIa)",
      "=0(비성별): 불필요(순 성별 위험만) — 재평가 지속",
      "연간 뇌졸중/색전률(Friberg, %/년): 0→0.2 · 1→0.6 · 2→2.2 · 3→3.2 · 4→4.8 · 5→7.2 · 6→9.7 · 7→11.2 · 8→10.8 · 9→12.2",
    ],
    worked: "75세 여성·HTN·DM → 5점 · 연 7.2% · high",
    apply: "심방세동 확진 대상 · 나이/성별 필수(불명 시 미산출 — 추측 금지) · CHF/HTN/DM/뇌졸중/혈관질환=문제목록 자동감지+오버라이드",
    source: "Lip GYH, Chest 2010 · 연간위험 Friberg L, Eur Heart J 2012(n=182,678) · 임계 ESC 2020",
    refs: [
      { label: "Lip GYH, et al. Refining clinical risk stratification (CHA₂DS₂-VASc). Chest 2010", url: pubmed("Lip 2010 CHA2DS2-VASc Chest refining stroke risk") },
      { label: "Friberg L, et al. 스웨덴 코호트 연간 위험(n=182,678). Eur Heart J 2012", url: pubmed("Friberg 2012 Eur Heart J atrial fibrillation stroke 182678") },
      { label: "2020 ESC AF 가이드라인(항응고 권고 임계)", url: pubmed("2020 ESC Guidelines atrial fibrillation Hindricks") },
    ],
  },
  hasbled: {
    title: "HAS-BLED (출혈 위험)",
    formula: "각 1점 합(max 9)",
    items: [
      "조절 안된 고혈압(SBP>160) · 비정상 신기능(투석/이식/Cr>2.26) · 비정상 간기능(간경변/효소↑)",
      "뇌졸중 병력 · 출혈력/소인 · 불안정 INR(TTR<60%)",
      "고령(>65) · 약물(항혈소판/NSAID) · 과음(≥8잔/주)",
    ],
    interp: "≥3 고위험 = 수정가능 인자(혈압·INR·병용약·음주) 교정·밀착 모니터링 신호 — 항응고 금기 아님.",
    apply: "항응고 (예정) 환자 대상 · 나이 필수 · 임상 항목은 문제목록 자동감지+임상 입력",
    source: "Pisters R, Chest 2010(Euro Heart Survey)",
    refs: [
      { label: "Pisters R, et al. HAS-BLED (Euro Heart Survey). Chest 2010", url: pubmed("Pisters 2010 HAS-BLED Chest bleeding risk") },
    ],
  },
  // ── VTE ─────────────────────────────────────────────────────────────
  padua: {
    title: "Padua (내과 입원 VTE 예방)",
    formula: "가점 합(max 20)",
    items: [
      "+3: 활동성 암 · 이전 VTE · 거동 제한 · 혈전성향",
      "+2: 최근(≤1개월) 외상/수술",
      "+1: ≥70세 · 심부전/호흡부전 · 급성 MI/뇌졸중 · 급성 감염/류마티스 · 비만(BMI≥30) · 호르몬 치료",
    ],
    interp: "≥4 고위험 → 약물 혈전예방 권장(출혈·혈소판저하·CrCl<30 등 금기 없으면). 예방 미시행 시 VTE ~11%.",
    worked: "75세·암(3)+거동 제한(3)+≥70세(1) → 7점 high",
    apply: "내과 입원 환자 대상 · 미입력 인자는 미충족 처리(과소평가 가능 표면화)",
    source: "Barbar S, J Thromb Haemost 2010",
    refs: [
      { label: "Barbar S, et al. Padua Prediction Score. J Thromb Haemost 2010", url: pubmed("Barbar 2010 Padua prediction score venous thromboembolism") },
    ],
  },
  caprini: {
    title: "Caprini RAM 2005 (외과 VTE 예방)",
    formula: "가중 인자 합 — 나이/BMI 자동 + 인자별 1/2/3/5점",
    items: [
      "+1: 나이 41–60 · BMI>25 · 소수술 · 최근 대수술 · 정맥류 · IBD · 다리 부종 · 급성 MI · CHF · 패혈증 · 폐질환 · COPD · 내과 와상 · 임신/피임/유산",
      "+2: 나이 61–74 · 관절경 · 대수술(>45분) · 복강경 · 악성종양 · 72h 와상 · 석고 고정 · 중심정맥관",
      "+3: 나이 ≥75 · 과거 VTE · ★가족력 VTE · Factor V Leiden · 프로트롬빈 20210A · 루푸스항응고인자 · 항카디오리핀 · 호모시스테인↑ · HIT · 기타 혈전성향",
      "+5: 관절치환 · 고관절/골반/다리 골절 · 뇌졸중 · 다발외상 · 척수손상",
    ],
    interp: "0–1 저(조기거동/기계적) · 2 중(기계적) · 3–4 고(약물+기계적) · ≥5 최고위험(약물+기계적·연장 고려).",
    worked: "65세(2)+BMI30(1)+대수술(2)+악성종양(2)+과거VTE(3) = 10점 최고위험",
    apply: "외과(수술) 환자 대상 · ★가족력 VTE=3점(MDCalc 1점 오분류를 원 2005 표·StatPearls 다출처 정합으로 정정) · 미입력 인자 미충족(과소평가 표면화)",
    source: "Caprini JA, Dis Mon 2005 (가족력 VTE=3점·다출처 정합)",
    refs: [
      { label: "Caprini JA. Thrombosis risk assessment. Dis Mon 2005", url: pubmed("Caprini 2005 Disease-a-Month thrombosis risk assessment") },
    ],
  },
  wellspe: {
    title: "Wells PE (폐색전 사전확률)",
    formula: "고정 가점 합(max 12.5) — 검사 전 확률(D-dimer/영상 전략 결정)",
    items: [
      "+3: 임상적 DVT 징후 · PE가 최우선 진단",
      "+1.5: HR>100 · 부동/수술(≤4주) · 과거 PE/DVT",
      "+1: 객혈 · 활동성 암",
    ],
    interp: "2단계(≤4 unlikely / >4 likely)가 실무 표준 — unlikely는 D-dimer 음성 시 영상 없이 배제.",
    bands: [
      "3단계: 저(0–1) · 중(2–6) · 고(≥7)",
      "2단계: ≤4 PE unlikely → D-dimer(음성 시 배제·PERC 병용 고려) · >4 PE likely → CT 폐혈관조영",
    ],
    apply: "PE 의심(진단 전) 대상 — 확진 후 중증도는 PESI/sPESI · 암·과거 VTE·최근 수술·HR 자동, 임상 징후는 임상 입력",
    source: "Wells PS, Ann Intern Med 2000 · 2단계 MDCalc",
    refs: [
      { label: "Wells PS, et al. Ann Intern Med 2000 / Thromb Haemost 2000(원 유도)", url: pubmed("Wells 2000 pulmonary embolism pretest probability d-dimer") },
    ],
  },
  wellsdvt: {
    title: "Wells DVT (심부정맥혈전 사전확률)",
    formula: "각 +1점, 대체진단이 동등 이상 유력하면 −2점",
    items: [
      "+1: 활동성 암 · 하지 마비/부동(석고) · 최근(≤12주) 와상/대수술 · 심부정맥 주행 압통 · 다리 전체 부종 · 종아리 둘레 반대측 대비 >3cm · 함요부종(증상측) · 측부 표재정맥(비정맥류) · 과거 DVT",
      "−2: 대체진단이 DVT 이상으로 유력",
    ],
    interp: "2단계 <2 unlikely / ≥2 likely(압박초음파). 확진은 초음파.",
    bands: ["3단계: 저(≤0) · 중(1–2) · 고(≥3)", "2단계: <2 unlikely(D-dimer 음성 시 배제) · ≥2 likely(압박초음파)"],
    apply: "DVT 의심(진단 전) 대상 · 암·과거 DVT 자동감지, 이학적 소견은 임상 입력",
    source: "Wells PS, Lancet 1997 · NEJM 2003",
    refs: [
      { label: "Wells PS, et al. Lancet 1997(원 유도) / NEJM 2003(개정 2단계)", url: pubmed("Wells 2003 NEJM d-dimer deep-vein thrombosis") },
    ],
  },
  aki: {
    title: "KDIGO AKI 병기 (급성신손상)",
    formula: "혈청 크레아티닌 기준 병기 — 급성 상승 성분이 있을 때만 병기 부여",
    items: [
      "급성 성분 판정: 기저 대비 ≥1.5배 또는 ≥0.3 mg/dL 상승(만성 안정 고Cr 오탐 방지)",
      "Stage 1: 1.5–1.9배 또는 ≥0.3 mg/dL 상승 · Stage 2: 2.0–2.9배 · Stage 3: ≥3배 또는 ≥4.0 mg/dL",
    ],
    interp: "급성 성분 없으면 Stage 0(고Cr이어도 AKI 아님). 소변량 기준은 별도(통상 미가용 — 크레아티닌 기준만).",
    worked: "Cr 1.0→2.4 = Stage 2 · 4.3→4.5(급성 성분 없음) = Stage 0",
    apply: "기저 Cr 필요(부재 시 미산출) · 혈청 Cr만 사용(요Cr/ACR 오염 배제 매칭)",
    source: "KDIGO 2012 AKI 임상진료지침",
    refs: [
      { label: "KDIGO Clinical Practice Guideline for Acute Kidney Injury (2012)", url: "https://kdigo.org/guidelines/acute-kidney-injury/" },
    ],
  },
  awol: {
    title: "AWOL (섬망 위험)",
    formula: "각 1점 합(max 4) — 입원 시점 층화",
    items: [
      "A: 나이 ≥80 · W: 'WORLD' 거꾸로 철자 실패 · O: 장소 지남력 저하 · L: 중등도 이상 질병중증도(간호사 평가)",
    ],
    interp: "≥3 고위험(예방 번들: 지남력·수면·조기거동·약물 검토) · 2 중등도 · ≤1 저위험.",
    bands: ["점수별 섬망 발생률(Douglas 2013): 0→2% · 1→4% · 2→14% · 3→20% · 4→64%"],
    apply: "내과 입원 대상 · 나이 필수 · 인지 항목(W/O/L)은 임상 입력(자동 추정 금지)",
    source: "Douglas VC, J Hosp Med 2013(AWOL Tool)",
    refs: [
      { label: "Douglas VC, et al. The AWOL tool. J Hosp Med 2013", url: pubmed("Douglas 2013 AWOL delirium prediction hospitalized") },
    ],
  },
  // ── 간 ──────────────────────────────────────────────────────────────
  fib4: {
    title: "FIB-4 (간섬유화 지수)",
    formula: "FIB-4 = (나이 × AST[U/L]) / (혈소판[10⁹/L] × √ALT[U/L]) — 피팅 계수 없는 순수 산술",
    interp: "진행성 섬유화(F3–F4) 선별 — 저 컷오프 미만이면 배제(NPV~90%), 고 컷오프 초과면 전문 평가/영상 탄성도.",
    bands: [
      "<1.3 저위험(배제) · 1.3–2.67 미결정(탄성도 등 2차 검사) · >2.67 고위험(전문 평가)",
      "≥65세는 저 컷오프 2.0 적용(연령 보정, AGA 2021)",
    ],
    worked: "60세·AST50·ALT30·PLT150 → 3.65 고위험",
    apply: "만성 간질환(NAFLD/MASLD 등) 선별 · AST/ALT/혈소판 자동 추출(근연 분석물질 오염 배제) · APRI 병용 일치도로 신뢰↑",
    source: "Sterling RK, Hepatology 2006 · NAFLD 컷오프 AGA 2021",
    refs: [
      { label: "Sterling RK, et al. FIB-4(원 유도·HCV/HIV). Hepatology 2006", url: pubmed("Sterling 2006 FIB-4 fibrosis HIV HCV Hepatology") },
      { label: "AGA Clinical Care Pathway(NAFLD 컷오프·연령 보정). Gastroenterology 2021", url: pubmed("Kanwal 2021 AGA clinical care pathway NAFLD fibrosis") },
    ],
  },
  apri: {
    title: "APRI (AST-혈소판 비 지수)",
    formula: "APRI = (AST / AST 정상상한[40 U/L]) / 혈소판[10⁹/L] × 100 — 순수 산술",
    interp: "유의 섬유화/간경변 선별 — FIB-4와 병용, 두 지수 일치 시 신뢰도↑(fibrosisConcordant).",
    bands: ["<0.5 배제 · 0.5–1.5 미결정 · >1.5 유의 섬유화(>2.0 간경변 시사)"],
    worked: "AST120·PLT100 → 3.0 고위험",
    apply: "만성 간질환 선별 · AST ULN=40 고정(WHO 지침)",
    source: "Wai CT, Hepatology 2003 · AST ULN 40 · WHO 간염 지침",
    refs: [
      { label: "Wai CT, et al. APRI(원 유도). Hepatology 2003", url: pubmed("Wai 2003 APRI aspartate aminotransferase platelet ratio index") },
      { label: "WHO 간염 지침(APRI 활용·AST ULN 40)", url: "https://www.who.int/health-topics/hepatitis" },
    ],
  },
  meldna: {
    title: "MELD-Na (말기 간질환 중증도)",
    formula: "MELD = (0.957·ln Cr + 0.378·ln 빌리루빈 + 1.120·ln INR + 0.6431) × 10 → MELD>11이면 + 1.32·(137−Na) − 0.033·MELD·(137−Na)",
    items: [
      "경계 처리: 각 값 floor 1.0 · Cr 상한 4.0(주2회 투석 시 4.0) · Na 125–137 클램프 · 최종 상한 40",
    ],
    interp: "말기 간질환 3개월 사망 위험·이식 대기 우선순위(2016 OPTN).",
    bands: ["3개월 사망률(Wiesner): ≤9→1.9% · 10–19→6.0% · 20–29→19.6% · 30–39→52.6% · ≥40→71.3%"],
    worked: "빌리루빈3.0·INR1.5·Cr1.2·Na130 → base 17 → MELD-Na 22",
    apply: "간경변(말기 간질환) 대상 · 검사값 자동 추출(혈청 Cr·총빌리루빈만 매칭) · MELD 3.0 병기 산출",
    source: "Kamath PS, Hepatology 2001 · Na보정 Kim WR NEJM 2008/OPTN 2016 · 사망률 Wiesner Gastro 2003",
    refs: [
      { label: "Kamath PS, et al. MELD(원 모델). Hepatology 2001", url: pubmed("Kamath 2001 model end-stage liver disease Hepatology") },
      { label: "Kim WR, et al. 나트륨 보정(MELD-Na). N Engl J Med 2008", url: pubmed("Kim 2008 hyponatremia MELD NEJM waiting list") },
      { label: "Wiesner R, et al. 3개월 사망률 브래킷. Gastroenterology 2003", url: pubmed("Wiesner 2003 MELD liver transplantation Gastroenterology") },
    ],
  },
  meld3: {
    title: "MELD 3.0 (말기 간질환 · 현 UNOS 표준)",
    formula: "round(1.33·여성 + 4.56·ln빌리루빈 + 0.82·(137−Na) − 0.24·(137−Na)·ln빌리루빈 + 9.09·lnINR + 11.14·lnCr + 1.85·(3.5−알부민) − 1.83·(3.5−알부민)·lnCr + 6)",
    items: ["경계: 빌리루빈/INR/Cr ≥1 · Cr 상한 3.0 · Na 125–137 · 알부민 1.5–3.5 · 최종 상한 40"],
    interp: "성별·알부민·상호작용 추가로 MELD-Na 대비 정밀(여성 과소평가 교정) — 현 UNOS/OPTN 배분 표준(2023).",
    bands: ["20↑ 이식평가 고려 · 30↑ 고위험(사망률 브래킷은 Wiesner 참고)"],
    worked: "여성·빌리루빈3.0·INR1.5·Cr1.2·Na130·알부민3.0 → 23 (남성 동일 입력 → 21)",
    apply: "간경변 대상 · MELD-Na와 병기 표시",
    source: "Kim WR, Gastroenterology 2021(MELD 3.0) · OPTN 2023 배분 표준",
    refs: [
      { label: "Kim WR, et al. MELD 3.0. Gastroenterology 2021", url: pubmed("Kim 2021 MELD 3.0 Gastroenterology sex albumin") },
      { label: "OPTN 정책(간 배분 — MELD 3.0 적용)", url: "https://optn.transplant.hrsa.gov/policies-bylaws/policies/" },
    ],
  },
  childpugh: {
    title: "Child-Pugh (간경변 등급)",
    formula: "5항목 각 1–3점 합(5–15)",
    items: [
      "빌리루빈(mg/dL): <2→1 · 2–3→2 · >3→3",
      "알부민(g/dL): >3.5→1 · 2.8–3.5→2 · <2.8→3",
      "INR: <1.7→1 · 1.7–2.3→2 · >2.3→3",
      "복수: 없음→1 · 경도→2 · 중등도 이상→3 · 간성뇌증: 없음→1 · Grade I–II→2 · III–IV→3",
    ],
    interp: "Class A(5–6) 대상성 · B(7–9) 유의 기능저하 · C(10–15) 비대상성.",
    bands: ["1년 생존(개략): A ~100% · B ~80% · C ~45%"],
    worked: "빌리루빈2.5(2)+알부민3.0(2)+INR1.8(2)+복수 경도(2)+뇌증 없음(1) = 9 → Class B",
    apply: "간경변 대상 · 복수/뇌증 등급은 임상 입력(문제목록 감지 시 미등급 경고) · HIS 계산 Child-Pugh 있으면 권위 소비·교차검증(불일치 표면화)",
    source: "Pugh RNH, Br J Surg 1973 · 생존 StatPearls · HIS 계산값 authoritative 우선 소비",
    refs: [
      { label: "Pugh RNH, et al. Br J Surg 1973(원 유도)", url: pubmed("Pugh 1973 transection oesophagus bleeding varices") },
    ],
  },
  // ── 폐렴 ─────────────────────────────────────────────────────────────
  curb65: {
    title: "CURB-65 (폐렴 중증도)",
    formula: "각 1점 합(max 5)",
    items: [
      "C 착란 · U 요소↑(BUN>19 mg/dL 또는 urea>7 mmol/L) · R 호흡수≥30 · B 혈압(SBP<90 또는 DBP≤60) · 65 나이≥65",
    ],
    interp: "외래/입원/ICU 처분 결정지원(지역사회획득폐렴 CAP).",
    bands: ["0–1 저위험(30일 사망 ~1.5% · 외래) · 2 중등도(~9.2% · 입원/관찰) · ≥3 고위험(~22% · 입원 · 4–5점 ICU 고려)"],
    apply: "CAP 확진 대상 · BUN·활력(동의 게이트)·나이 자동, 착란=HIS GCS/ACVPU+문제목록+임상 입력 · 결측 0 처리(과소평가 표면화)",
    source: "Lim WS, Thorax 2003 · 사망률/처분 MDCalc",
    refs: [
      { label: "Lim WS, et al. CURB-65(원 유도·검증). Thorax 2003", url: pubmed("Lim 2003 Thorax CURB-65 community acquired pneumonia severity") },
    ],
  },
  giBleed: {
    title: "Glasgow-Blatchford (상부위장관 출혈)",
    formula: "가산 점수(max 23) — 검사·활력·병력, 내시경 불요(입원 전 산출 가능)",
    items: [
      "요소(mmol/L): 6.5–7.9 +2 · 8.0–9.9 +3 · 10.0–24.9 +4 · ≥25 +6 (BUN mg/dL ×0.357 환산)",
      "혈색소(g/dL): 남 12.0–12.9 +1·10.0–11.9 +3·<10 +6 / 여 10.0–11.9 +1·<10 +6 (성별특이 밴드)",
      "SBP: 100–109 +1 · 90–99 +2 · <90 +3 / 맥박≥100 +1 · 흑색변 +1 · 실신 +2 · 간질환 +2 · 심부전 +2",
    ],
    interp: "병원 기반 개입(내시경 치료·수혈·수술)/사망 위험 계층화 — 저위험 외래 관리 선별.",
    bands: ["0–1 저위험(외래 관리 가능 · Stanley BMJ 2017/NICE) · 2–6 중등도(입원 평가) · ≥7 고위험(개입 가능성 높음)"],
    apply: "상부위장관 출혈 의심/확진 대상 · BUN·Hb(HbA1c/MCH 오염 배제)·활력(동의 게이트)·문제목록 자동 + 임상 입력 · 성별 미상 미산출 · 결측 0 처리(과소평가 표면화)",
    source: "Blatchford Lancet 2000 · 저위험 컷오프 Stanley BMJ 2017/NICE CG141",
    refs: [
      { label: "Blatchford O, et al. A risk score to predict need for treatment for upper-gastrointestinal haemorrhage. Lancet 2000", url: pubmed("Blatchford risk score upper gastrointestinal haemorrhage Lancet 2000") },
      { label: "Stanley AJ, et al. Comparison of risk scoring systems for upper GI bleeding: international multicentre study. BMJ 2017", url: pubmed("Stanley 2017 BMJ risk scoring upper gastrointestinal bleeding multicentre") },
    ],
  },
  bisap: {
    title: "BISAP (급성 췌장염 조기 사망위험)",
    formula: "각 1점 합(max 5) — 입원 24시간 내 값",
    items: [
      "B BUN>25 mg/dL · I 의식변화(GCS<15) · S SIRS≥2 · A 나이>60 · P 흉수(영상)",
      "SIRS(ACCP/SCCM): 체온<36/>38℃ · 맥박>90 · 호흡수>20(또는 PaCO₂<32) · WBC<4/>12×10³/µL(또는 밴드형>10%)",
    ],
    interp: "약 18,000례 유도·18,000례 검증(AUC 0.82) — 조기(24h) 중증화·사망 위험 계층화.",
    bands: ["<2점 저위험(사망 <1%) · ≥3점 중증 위험 증가(5–20% — 집중 모니터·ICU 평가)"],
    apply: "급성 췌장염 확진 대상 · BUN·WBC(요 에스터라제 오염 배제)·활력(동의 게이트)·의식(HIS GCS/ACVPU) 자동 · 흉수=영상/임상 입력 · 결측 0 처리(과소평가 표면화)",
    source: "Wu BU, Gut 2008 · SIRS=ACCP/SCCM 표준",
    refs: [
      { label: "Wu BU, et al. The early prediction of mortality in acute pancreatitis: a large population-based study. Gut 2008", url: pubmed("Wu 2008 Gut early prediction mortality acute pancreatitis BISAP") },
    ],
  },
  // ── PE 중증도(확진) ──────────────────────────────────────────────────
  spesi: {
    title: "sPESI (확진 PE 30일 사망 위험 · 단순화)",
    formula: "각 1점 합(max 6)",
    items: [
      "나이 >80 · 암 병력 · 만성 심폐질환(심부전 또는 만성폐질환)",
      "HR ≥110 · SBP <100 · SpO₂ <90%",
    ],
    interp: "0 = 저위험(외래 치료 고려 가능) · ≥1 = 고위험(입원 · 트로포닌/RV 심폐기능 평가).",
    bands: [
      "0점: 30일 사망 1.0%(95% CI 0.0–2.1 · 유도) / 1.1%(RIETE 외부검증)",
      "≥1점: 30일 사망 10.9%(95% CI 8.5–13.2 · 유도) / 8.9%(RIETE 외부검증)",
    ],
    worked: "81세·암·만성심폐·HR110·SBP99·SpO₂89 → 6점 고위험 (80세·정상활력 → 0점 저위험)",
    apply: "확진 급성 PE 대상(사전확률은 Wells PE) · 나이·병력·활력 자동(동의 게이트) · 결측 활력 0 처리(과소평가 표면화)",
    source: "Jiménez D, Arch Intern Med 2010",
    refs: [
      { label: "Jiménez D, et al. Simplification of the PESI. Arch Intern Med 2010;170:1383-9", url: pubmed("Jimenez 2010 simplified pulmonary embolism severity index") },
    ],
  },
  pesi: {
    title: "PESI (확진 PE 30일 사망 위험 · 원판)",
    formula: "11변수 가중 합 — 나이가 기본점(세=점)",
    items: [
      "나이(세) 그대로 + 남성 +10 · 암 +30 · 심부전 +10 · 만성폐질환 +10",
      "HR≥110 +20 · SBP<100 +30 · RR≥30 +20 · 체온<36℃ +20 · 의식변화 +60 · SpO₂<90% +20",
    ],
    interp: "등급 I–II는 외래 치료 고려, III–V는 입원(IV–V 상급 모니터링).",
    bands: [
      "I ≤65점: 30일 사망 0.0–1.6% · II 66–85: 1.7–3.5% (외래 고려)",
      "III 86–105: 3.2–7.1% · IV 106–125: 4.0–11.4% · V >125: 10.0–24.5% (입원·모니터링)",
    ],
    worked: "70세 남·암·심부전·만성폐·HR115·SBP95·RR32·35.5℃·의식변화·SpO₂88 → 300점 V등급",
    apply: "확진 급성 PE 대상 · 결측 활력/성별 0 처리 + missingInputs 표면화(과소평가 경고)",
    source: "Aujesky D, AJRCCM 2005 · 등급 사망률 MDCalc",
    refs: [
      { label: "Aujesky D, et al. PESI(원 유도·검증). Am J Respir Crit Care Med 2005;172:1041-6", url: pubmed("Aujesky 2005 prognostic model pulmonary embolism derivation validation") },
      { label: "MDCalc — PESI 계산기(등급 사망률 범위)", url: "https://www.mdcalc.com/calc/1304/pulmonary-embolism-severity-index-pesi" },
    ],
  },
  peCategory: {
    title: "급성 PE 임상분류 A–E (2026 AHA/ACC)",
    formula: "중증도 점수 + 심폐기능(트로포닌·RV) + 혈역학 통합 분류 — massive/submassive 폐기(첫 미국 통합 가이드라인)",
    bands: [
      "A: 무증상 우연발견 → 응급실 귀가 고려(항응고는 혈전 위치/DVT 기준)",
      "B: 증상 + 저중증(sPESI 0 / PESI I–II) → 조기퇴원·외래 합리적(추적 전제)",
      "C: 고중증(sPESI≥1 / PESI III–V / Hestia≥1) → 입원·24–72h 관찰 — C1 트로포닌·RV 둘 다 음성 · C2 1개 양성 · C3 둘 다 양성",
      "D: 초기 심폐부전 — D1 일과성 저혈압 · D2 +관류저하(젖산↑·AKI·핍뇨) → 혈역학 지원·카테터/기계적 치료 고려 가능",
      "E: 심폐부전 — E1 지속 저혈압(승압제 반응) · E2 불응성 쇼크/심정지 → 고급치료 권고(E2 VA-ECMO 고려)",
      "R 수식어: 저산소·빈호흡·산소요구↑ 시 부가(예: C2R)",
    ],
    interp: "축은 해부학적 혈전 부담이 아닌 생리학적 영향. 처치 상세는 원문 가이드라인 우선.",
    apply: "확진 급성 PE 대상 · 혈역학(D/E)·트로포닌·RV·증상 여부=임상 입력(자동 추정 금지) · 중증도 미상→분류 보류 · C1은 두 마커 모두 평가된 경우에만(과소분류 방지) · SBP<90 관측 시 D/E 감별 입력 요구 표면화",
    source: "2026 AHA/ACC 급성 PE 가이드라인(Circulation 2026)",
    refs: [
      { label: "2026 AHA/ACC/멀티소사이어티 급성 PE 가이드라인. Circulation 2026", url: "https://www.ahajournals.org/doi/10.1161/CIR.0000000000001415" },
      { label: "Guideline-at-a-Glance(요약). JACC 2026", url: "https://www.jacc.org/doi/10.1016/j.jacc.2025.12.023" },
    ],
  },
  // ── 심혈관 10년 위험 — 다모델 패널(clinical-algorithm-spec §1) ────────
  kcvd: {
    title: "K-CVD (한국인 ASCVD 10년) · preferred",
    formula: "성별 Cox 비례위험 — risk = [1 − S0(10)^exp(Σβ·x)] × 100",
    items: [
      "변수: 연령 · SBP(×치료 상호작용) · ln(총콜레스테롤)/ln(HDL)(중심화 없는 raw ln) · 흡연 · 당뇨 · 요단백(딥스틱 서수 1–6)",
      "상호작용: SBP×항고혈압약 · 여성 지질약×TC",
    ],
    interp: "한국인(NHIS-NSC 325,934명) 유도·검증 — 시간의존 AUC 0.846. 국내 preferred 모델.",
    bands: ["범주(ACC/AHA 참고): 저 <5% · 경계 5–7.5% · 중등도 7.5–20% · 고 ≥20%"],
    worked: "참조벡터 재현: 50세·SBP130·TC180·HDL35·당뇨·흡연·음성뇨·미치료 → 남 2.51% · 여 1.48%",
    apply: "한국 성인 대상 · 계수 = 논문 Suppl 3 프로그램 추출·worked example 재현 게이트(_COEF_VERIFIED) · PCE의 한국인 오보정(남 과대·여 과소) 교정",
    source: "Korean CVD risk model, Epidemiol Health 2023;45:e2023052 · Suppl 3 계수·S0 전사(_COEF_VERIFIED)",
    refs: [
      { label: "K-CVD 원 논문. Epidemiol Health 2023;45:e2023052 (PMC10593588)", url: "https://pmc.ncbi.nlm.nih.gov/articles/PMC10593588/" },
    ],
  },
  prevent: {
    title: "AHA PREVENT (2023) · 인종무관",
    formula: "성별 방정식(비HDL·eGFR 스플라인·상호작용) → 10/30년 ASCVD·심부전·총CVD",
    items: [
      "변수: 연령 · 비HDL(mg/dL→mmol/L ×0.02586) · HDL · SBP(치료 여부) · 당뇨 · 흡연 · eGFR(CKD-EPI 2021) · BMI(HF식)",
      "add-on 자동 선택(가용 시): HbA1c(당뇨 정밀화) · UACR(mg/g·ln항, 신장 정밀화) · 둘 다면 full 모델(SDI는 한국 부재 → 결측 지표 경로)",
    ],
    interp: "심장-신장-대사(CKM) 통합·인종무관 — PCE ~2배 과대예측 교정. 유효 30–79세(30년식은 30–59세).",
    worked: "50세 여성·SBP160(치료)·당뇨·eGFR90·BMI35 → 10년 ASCVD 9.2% · 총CVD 14.7% · HF 8.1%(vignette 정확 재현) · +UACR 40 → 9.9%(Khan S12 재현)",
    apply: "30–79세 · 계수 = PooledCohort xlsx 프로그램 추출(손전사 금지)·vignette 교차검증(_COEF_VERIFIED) · K-CVD 부재/부적합 시 2순위",
    source: "Khan SS, Circulation 2024(AHA PREVENT) · 계수 bcjaeger/PooledCohort coefs_prevent.xlsx 추출(_COEF_VERIFIED)",
    refs: [
      { label: "Khan SS, et al. AHA PREVENT equations. Circulation 2024", url: pubmed("Khan PREVENT equations Circulation cardiovascular kidney metabolic") },
      { label: "bcjaeger/PooledCohort(검증 계수·오픈소스)", url: "https://github.com/bcjaeger/PooledCohort" },
    ],
  },
  score2ap: {
    title: "SCORE2 Asia-Pacific (2025 · 범아시아 재보정)",
    formula: "SCORE2(2021) 성별 β·S0(10) + 아·태 region 재보정(scale1/scale2) — 한국=Low risk region",
    items: [
      "변수: 연령(40–69) · 흡연 · SBP · 총콜레스테롤 · HDL(전부 연령 상호작용 포함)",
      "재보정: 한국 NHIS 포함 아·태 코호트 region 배수(supplement Table 5)",
    ],
    interp: "10년 치명+비치명 CVD 위험(%) — PREVENT/K-CVD와 교차검증 병기(다모델 비교 표시).",
    worked: "50세 남·Low region·흡연·비당뇨·SBP140·TC5.5·HDL1.3 → 10.3%(R 패키지 예제 정확 재현)",
    apply: "40–69세 비당뇨 스크리닝 전용(당뇨는 SCORE2-Diabetes 별도 → 당뇨 시 미산출) · 계수 = CRAN RiskScorescvd machine-readable 전사",
    source: "SCORE2 2021(Eur Heart J)+AP suppl · 여성계수 CRAN RiskScorescvd · region scale Europe PMC Table 5",
    refs: [
      { label: "SCORE2 working group. Eur Heart J 2021(기반 모델)", url: "https://doi.org/10.1093/eurheartj/ehab309" },
      { label: "SCORE2 Asia-Pacific. Eur Heart J 2025;46(8):702(재보정)", url: pubmed("SCORE2 Asia-Pacific 2025 European Heart Journal recalibration") },
      { label: "CRAN RiskScorescvd(machine-readable 계수)", url: "https://cran.r-project.org/package=RiskScorescvd" },
    ],
  },
  pce: {
    title: "ASCVD-PCE (Pooled Cohort · 2013) · 레거시",
    formula: "성별·인종별 Cox — ln연령·ln콜레스테롤(TC/HDL)·lnSBP(치료 여부)·흡연·당뇨(+상호작용) → 10년 ASCVD %",
    interp: "미국 코호트 유도 — 한국인 체계적 오보정(~2배 과대, KHS/KoGES 문헌 확정) → caution·비교용.",
    worked: "외부 앵커 재현: 55세 여성 표준 프로필 → 2.1%",
    apply: "40–79세 · White/Other 계수만 구현(AA 별도식 미구현) · 단독 임상결정 비권장(K-CVD/PREVENT 권장)",
    source: "Goff DC, Circulation 2014(ACC/AHA 2013 가이드라인) · 외부앵커 55F=2.1% 재현",
    refs: [
      { label: "Goff DC, et al. 2013 ACC/AHA CV Risk Guideline. Circulation 2014;129(25 Suppl 2):S49", url: pubmed("Goff 2013 ACC AHA guideline assessment cardiovascular risk pooled cohort") },
    ],
  },
  ukpds: {
    title: "UKPDS 56 (당뇨 CHD 10년)",
    formula: "T2DM 특이 위험엔진 — 연령·성별·흡연·HbA1c·SBP·TC/HDL 비·당뇨 이환기간",
    interp: "제2형 당뇨 환자의 관상동맥심질환(CHD) 10년 위험(%) — 당뇨 보조 모델.",
    apply: "T2DM 대상 · 구식(2001) — SCORE2-Diabetes 도입 시 대체 검토 예정",
    source: "Stevens RJ, Clin Sci 2001(UKPDS 56)",
    refs: [
      { label: "Stevens RJ, et al. UKPDS 56 risk engine. Clin Sci (Lond) 2001", url: pubmed("Stevens 2001 UKPDS 56 coronary heart disease risk engine") },
    ],
  },
  // ── 신장(clinical-algorithm-spec §2) ─────────────────────────────────
  egfr: {
    title: "eGFR (CKD-EPI 2021 · 인종배제)",
    formula: "eGFR = 142 × min(Cr/κ,1)^α × max(Cr/κ,1)^−1.200 × 0.9938^연령 × 1.012(여성)",
    items: ["κ: 여성 0.7 · 남성 0.9 / α: 여성 −0.241 · 남성 −0.302 (혈청 Cr mg/dL)"],
    interp: "추정 사구체여과율(mL/min/1.73㎡) — CKD 병기의 기반.",
    bands: ["G1 ≥90 · G2 60–89 · G3a 45–59 · G3b 30–44 · G4 15–29 · G5 <15"],
    apply: "성인(≥18세) 표준식(소아는 Schwartz 별도) · 혈청 Cr만 매칭(요Cr 오염 배제)",
    source: "Inker LA, NEJM 2021(race-free CKD-EPI) · MDCalc 교차검증",
    refs: [
      { label: "Inker LA, et al. New creatinine- and cystatin C–based equations without race. N Engl J Med 2021", url: pubmed("Inker 2021 NEJM GFR estimating equation without race") },
    ],
  },
  kdigo: {
    title: "KDIGO CKD 위험범주 (eGFR×알부민뇨)",
    formula: "eGFR 단계(G1–G5) × 알부민뇨 단계(A1–A3) 히트맵 → 저/중/고/초고 위험",
    items: ["알부민뇨(ACR, mg/g): A1 <30 · A2 30–300 · A3 >300 (ACR = 요알부민/요크레아티닌)"],
    interp: "CKD 예후(진행·심혈관·사망) 위험 색상 등급 — 모니터링/의뢰 빈도 결정지원.",
    apply: "⛓ ACR은 요알부민+요크레아티닌 동시 가용 시(입력 게이트) · eGFR만으로는 G단계만",
    source: "KDIGO 2012 CKD 임상진료지침(heat map)",
    refs: [
      { label: "KDIGO 2012 CKD Evaluation & Management 지침(heat map)", url: "https://kdigo.org/guidelines/ckd-evaluation-and-management/" },
    ],
  },
  // ── 조기경보(clinical-algorithm-spec §5) ─────────────────────────────
  news2: {
    title: "NEWS2 (국가 조기경보점수 2)",
    formula: "7개 생리 파라미터 가중 합(각 0–3점) — 공개 룩업 표 그대로(추정/학습 아님)",
    items: [
      "호흡수: ≤8→3 · 9–11→1 · 12–20→0 · 21–24→2 · ≥25→3",
      "SpO₂(Scale 1): ≥96→0 · 94–95→1 · 92–93→2 · ≤91→3 · 산소보충 중 +2",
      "SBP: ≤90→3 · 91–100→2 · 101–110→1 · 111–219→0 · ≥220→3",
      "맥박: ≤40→3 · 41–50→1 · 51–90→0 · 91–110→1 · 111–130→2 · ≥131→3",
      "체온: ≤35.0→3 · 35.1–36.0→1 · 36.1–38.0→0 · 38.1–39.0→1 · ≥39.1→2",
      "의식(ACVPU): Alert→0 · 그 외(착란/음성/통증/무반응)→3",
    ],
    interp: "합산 밴드로 모니터링/에스컬레이션 결정 — 7개 전부 필요(부분 집계 무효).",
    bands: ["0 일상 · 1–4 저(간호사 평가) · 단일 항목 3점 red flag(저~중·의사 검토) · 5–6 중(긴급 검토) · ≥7 고(응급 대응)"],
    apply: "일반병동 성인 대상 · 활력=twin_vitals(동의 게이트) · 의식/산소보충 부재 시 Alert/air 가정(가정 플래그 표기) · Scale 2(고탄산 호흡부전)는 미적용",
    source: "Royal College of Physicians, NEWS2 2017 · 의식은 HIS ACVPU(LOINC 80288-4) 소비",
    refs: [
      { label: "Royal College of Physicians. NEWS2 (2017 표준)", url: pubmed("National Early Warning Score NEWS2 Royal College Physicians 2017") },
    ],
  },
  // ── 종합 위험지수(트윈 합성·비공표) ───────────────────────────────────
  riskindex: {
    title: "종합 위험지수 (트윈 합성 · 참고용)",
    formula: "가중 정규화 합(0–1) — 각 인자를 임상범위로 0–1 정규화 후 가중",
    items: [
      "가중치: HbA1c 0.30(5.5–10%) · SBP 0.20(120–180) · eGFR 0.20(90–15 역방향) · LDL 0.15(100–190) · 흡연 0.10 · 연령 0.05(40–80)",
    ],
    interp: "저 <0.3 · 중 0.3–0.6 · 고 ≥0.6 — 기여 인자 내림차순 표시.",
    apply: "★공표 점수 아님 — 트윈 자체 투명 가중 보조지표. 임상 결정은 공인 모델(K-CVD/PREVENT 등) 우선",
    source: "트윈 자체 정의(risk/clinical.py::risk_index) · 비공표·참고용 결정지원·비진단",
    refs: [
      { label: "정본: docs/02-design/clinical-algorithm-spec.md(투명 가중 정의)" },
    ],
  },
};
