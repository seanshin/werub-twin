// 사용 매뉴얼(사용자 가이드) — 정적 콘텐츠(서버 컴포넌트). 기능·정보 노출·모델 해설·안전 원칙.
// 진입: 환자 의무기록 차트 헤더 "🗂 의무기록 차트" 옆 "📖 매뉴얼" 링크 + 대시보드 유틸 링크.

import type { CSSProperties } from "react";

const wrap: CSSProperties = { maxWidth: 980, margin: "0 auto", padding: "20px 20px 80px" };
const card: CSSProperties = {
  background: "var(--card)", border: "1px solid var(--border)", borderRadius: "var(--r-card, 14px)",
  padding: "18px 20px", marginBottom: 16, boxShadow: "var(--sh-card)",
};
const h2: CSSProperties = { font: "var(--t-h2)", color: "var(--fg)", margin: "0 0 10px", display: "flex", alignItems: "center", gap: 8 };
const p: CSSProperties = { font: "var(--t-body)", color: "var(--fg-2)", margin: "0 0 8px", lineHeight: 1.7 };
const cap: CSSProperties = { font: "var(--t-cap)", color: "var(--fg-3)" };
const th: CSSProperties = { textAlign: "left", font: "var(--t-cap)", color: "var(--fg-3)", padding: "8px 10px", borderBottom: "1px solid var(--border-strong)", whiteSpace: "nowrap" };
const td: CSSProperties = { font: "var(--t-cap)", color: "var(--fg-2)", padding: "8px 10px", borderBottom: "1px solid var(--border)", verticalAlign: "top" };
const tag = (bg: string, fg: string): CSSProperties => ({ display: "inline-block", padding: "2px 8px", borderRadius: 999, background: bg, color: fg, font: "var(--t-cap)", fontWeight: 600 });

function Anchor({ id, children }: { id: string; children: React.ReactNode }) {
  return <span id={id} style={{ scrollMarginTop: 20 }}>{children}</span>;
}

/** 검증수준 배지(§7 거버넌스) */
function Lvl({ level }: { level: "검증" | "부분" | "게이트" | "표준" }) {
  const m = {
    "검증": ["var(--risk-low-bg)", "var(--risk-low)"],
    "부분": ["var(--risk-med-bg)", "var(--risk-med)"],
    "게이트": ["var(--border)", "var(--fg-3)"],
    "표준": ["var(--ai-bg)", "var(--ai)"],
  }[level];
  return <span style={tag(m[0], m[1])}>{level}</span>;
}

const TABS: [string, string][] = [
  ["요약", "환자 표지 + NEWS2 + 주요 위험 한눈 요약(첫 진입 화면)."],
  ["문제목록", "활성 문제(진단·위험)를 POMR 형식으로 정리."],
  ["활력·NEWS2", "활력징후 플로우시트 + NEWS2 조기경보 점수·밴드(low/medium/high)."],
  ["검사", "검사 시계열·추세, eGFR(CKD-EPI)·KDIGO 단계 포함."],
  ["위험평가", "다모델 심혈관 위험(주모델 강조 + 비교 접이식) · 기여인자 · KDIGO."],
  ["투약", "투약 목록 + 상호작용(DUR)·ADR 점검."],
  ["영상", "PACS 연동 판독(TotalSegmentator 메시·심장 EP LAT·12리드 ECG·MedGemma 판독)."],
  ["경과·추세", "24h 위험 궤적(기울기·EWMA)·악화 감지."],
  ["트윈시각화", "3D 환자 아바타(위험 색상·호흡·박동) — 진입 시 로드."],
  ["의사결정지원", "치료 What-if(금연·강압·혈당·스타틴) 시나리오 델타."],
  ["인계", "SBAR 인수인계 자동 생성 → FHIR 기록(선택)."],
  ["감사", "이 환자 접근·기록 감사 로그(PHI 추적성)."],
];

const MODELS: { name: string; use: string; lvl: "검증" | "부분" | "게이트" | "표준"; note: string }[] = [
  { name: "K-CVD (2023)", use: "한국인 10년 ASCVD — 기본(preferred)", lvl: "검증", note: "한국 NHIS 유도·성별 특이. 한국인은 이 모델 우선." },
  { name: "AHA PREVENT (2023)", use: "10/30년 ASCVD·총CVD·심부전", lvl: "검증", note: "현대 국제·race-free·CKM 통합. HbA1c 정밀화. 30년식은 30–59세만(외삽 거부)." },
  { name: "ACC/AHA PCE (2013)", use: "10년 ASCVD(참고)", lvl: "검증", note: "⚠ 한국인 ~2배 과대예측 보고 — 절대위험 해석 주의." },
  { name: "SCORE2-AP (2025)", use: "범아시아 10년 CVD 교차검증", lvl: "검증", note: "한국 Low region 보정. 비당뇨 스크리닝 대상." },
  { name: "UKPDS 56", use: "당뇨 특이 CHD 10년", lvl: "검증", note: "당뇨 환자만. 구식(2001)." },
  { name: "NEWS2 (RCP 2017)", use: "임상 악화 조기경보", lvl: "표준", note: "결정론적 7-파라미터. 병동·ICU." },
  { name: "CKD-EPI 2021", use: "eGFR 추정 + KDIGO 병기", lvl: "표준", note: "race-free 표준 추정식(예측 모델 아님)." },
];

// 전체 위험 알고리즘 인벤토리(출처 추적) — 상세 명세는 docs/02-design/clinical-algorithm-spec.md.
const ALGOS: { dom: string; scores: string; src: string }[] = [
  { dom: "심혈관 ASCVD", scores: "K-CVD · PREVENT · SCORE2-AP · PCE · UKPDS", src: "Epidemiol Health 2023 · Circulation 2023 · CRAN/Europe PMC · Circulation 2014 · Clin Sci 2001" },
  { dom: "신장 CKD/AKI", scores: "CKD-EPI 2021 · KDIGO CKD · KDIGO AKI 병기", src: "NEJM 2021 · KDIGO 2012" },
  { dom: "심방세동", scores: "CHA₂DS₂-VASc · HAS-BLED", src: "Lip 2010 · Friberg 2012 · ESC 2020 · Pisters 2010" },
  { dom: "정맥혈전(VTE)", scores: "Padua · Caprini · Wells PE · Wells DVT", src: "Barbar 2010 · Caprini 2005 · Wells 2000/1997" },
  { dom: "폐색전 중증도(확진)", scores: "PESI · sPESI · 임상분류 A–E", src: "Aujesky 2005 · Jiménez 2010 · AHA/ACC 2026" },
  { dom: "입원·섬망", scores: "NEWS2 · AWOL", src: "RCP 2017 · Douglas 2013" },
  { dom: "간질환", scores: "FIB-4 · APRI · MELD-Na · MELD 3.0 · Child-Pugh", src: "Sterling 2006 · Wai 2003 · Kamath 2001 · Kim 2021/OPTN 2023 · Pugh 1973" },
  { dom: "폐렴", scores: "CURB-65", src: "Lim 2003" },
  { dom: "소화기 출혈", scores: "Glasgow-Blatchford(GBS)", src: "Blatchford Lancet 2000 · Stanley BMJ 2017" },
  { dom: "급성 췌장염", scores: "BISAP", src: "Wu Gut 2008" },
];

export default function ManualPage() {
  return (
    <main style={wrap}>
      {/* 헤더 */}
      <div style={{ ...card, background: "linear-gradient(180deg, var(--bg-elev), var(--card))" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 16, flexWrap: "wrap" }}>
          <a href="/" style={{ color: "var(--link)", textDecoration: "none", font: "var(--t-cap)", fontWeight: 600 }}>← 대시보드</a>
          <span style={{ flex: 1 }} />
          <span style={cap}>Medical Digital Twin · 사용 매뉴얼</span>
        </div>
        <h1 style={{ font: "var(--t-h1)", color: "var(--fg)", margin: "10px 0 6px" }}>📖 사용 매뉴얼</h1>
        <p style={p}>
          병원 운영·환자 임상 디지털 트윈의 화면 구성, 정보 읽는 법, 위험 모델 해설과 안전 원칙을 안내합니다.
          모든 산출물은 <b>임상 의사결정 지원(참고)</b>이며 진단이 아닙니다.
        </p>
        <nav style={{ display: "flex", flexWrap: "wrap", gap: 8, marginTop: 8 }}>
          {[["safety", "안전 원칙"], ["dashboard", "대시보드"], ["chart", "의무기록 차트"], ["models", "위험 모델"], ["badges", "배지·검증수준"], ["integration", "외부 연동"], ["flow", "권장 흐름"]].map(([id, t]) => (
            <a key={id} href={`#${id}`} style={{ ...tag("var(--el)", "var(--link)"), textDecoration: "none" }}>{t}</a>
          ))}
        </nav>
      </div>

      {/* 안전 원칙 */}
      <section style={card}>
        <h2 style={h2}><Anchor id="safety">🛡 안전 원칙 · 데이터 정책</Anchor></h2>
        <ul style={{ ...p, paddingLeft: 18, margin: 0 }}>
          <li><b>참고용 · 진단 아님</b> — 모든 위험·요약·AI 산출은 임상 판단을 보조하며 개별화·가이드라인 우선.</li>
          <li><b>PHI 최소 저장</b> — 트윈 DB에는 식별정보를 저장하지 않고 파생지표만 보관, 환자 상세는 온디맨드로 HIS(FHIR)에서 조회하며 접근은 전건 감사됩니다.</li>
          <li><b>입력 가정 표면화</b> — 값이 없으면 중립값을 가정하고 화면에 명시합니다(예: 흡연 미제공 → <i>비흡연 가정</i>, 위험 과소평가 주의).</li>
          <li><b>AI 기록은 4중 게이트</b> — LLM/에이전트의 의료기록 쓰기는 플래그·확인·SMART 세션·관리자 권한을 모두 통과해야 하며 단독 쓰기가 불가합니다.</li>
        </ul>
      </section>

      {/* 대시보드 */}
      <section style={card}>
        <h2 style={h2}><Anchor id="dashboard">🖥 대시보드 (홈)</Anchor></h2>
        <p style={p}>병원 운영 상태와 환자 위험을 한 화면에 집계합니다.</p>
        <ul style={{ ...p, paddingLeft: 18, margin: 0 }}>
          <li><b>운영 KPI</b> — 병상 점유·기기 점검 준수·ICU/ER/OR 상태 및 24h 예측(포화 ETA).</li>
          <li><b>워크리스트(트리아지)</b> — 악화 위험 순 환자 우선순위. 클릭 시 해당 환자 의무기록 차트로 이동.</li>
          <li><b>코호트(집단 트윈)</b> — 병동 계층 위험 분포·평균·악화 집계(비PHI).</li>
          <li><b>알림</b> — 규칙 기반 라우팅·확인/해결. 관리자에게 감사·알림 라우팅 콘솔 노출.</li>
          <li><b>운영 브리핑</b> — 비PHI 집계를 MD/CSV로 내보내기.</li>
        </ul>
      </section>

      {/* 의무기록 차트 */}
      <section style={card}>
        <h2 style={h2}><Anchor id="chart">🗂 환자 의무기록 차트 (12탭)</Anchor></h2>
        <p style={p}>의무기록형(POMR) 12개 탭으로 환자 상태를 수직 슬라이스합니다.</p>
        <div style={{ overflowX: "auto" }}>
          <table style={{ borderCollapse: "collapse", width: "100%", minWidth: 520 }}>
            <thead><tr><th style={th}>탭</th><th style={th}>내용</th></tr></thead>
            <tbody>
              {TABS.map(([t, d]) => (
                <tr key={t}><td style={{ ...td, fontWeight: 600, color: "var(--fg)", whiteSpace: "nowrap" }}>{t}</td><td style={td}>{d}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* 위험 모델 */}
      <section style={card}>
        <h2 style={h2}><Anchor id="models">🧮 위험 모델 · 알고리즘 (출처 추적)</Anchor></h2>
        <p style={p}>
          위험평가 탭은 <b>다모델 패널</b>로 주모델을 강조하고 나머지를 비교로 제공합니다. 한국인 환자는 <b>K-CVD</b>가 기본(preferred)이며,
          모델마다 검증수준(§7)을 함께 표기합니다.
        </p>
        <div style={{ overflowX: "auto" }}>
          <table style={{ borderCollapse: "collapse", width: "100%", minWidth: 620 }}>
            <thead><tr><th style={th}>심혈관·신장 모델</th><th style={th}>용도</th><th style={th}>검증</th><th style={th}>비고</th></tr></thead>
            <tbody>
              {MODELS.map((m) => (
                <tr key={m.name}>
                  <td style={{ ...td, fontWeight: 600, color: "var(--fg)", whiteSpace: "nowrap" }}>{m.name}</td>
                  <td style={td}>{m.use}</td>
                  <td style={td}><Lvl level={m.lvl} /></td>
                  <td style={td}>{m.note}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <h3 style={{ ...h2, fontSize: 15, marginTop: 20 }}>전체 위험 알고리즘 인벤토리 · 출처</h3>
        <p style={p}>
          트윈이 산출하는 전 도메인 위험 점수와 그 <b>권위 출처</b>입니다. 각 알고리즘의 정확한 계산식·컷오프·worked
          example(재현 검증값)·구현 위치·검증 수준은 <b>출처 추적 명세</b>에 유지됩니다 —
          <code style={{ font: "var(--t-cap)", background: "var(--bg-elev)", padding: "1px 6px", borderRadius: 5 }}>docs/02-design/clinical-algorithm-spec.md</code>
          (임상·규제 검토용, IEC 62304·ISO 14971 근거).
        </p>
        <div style={{ border: "1px solid var(--border)", borderLeft: "3px solid var(--accent, var(--link))",
          background: "var(--el)", borderRadius: 8, padding: "12px 14px", margin: "6px 0 4px" }}>
          <div style={{ font: "var(--t-body)", fontWeight: 700, color: "var(--fg)", marginBottom: 4 }}>
            📄 의료진 검토용 임상 알고리즘 논문집
          </div>
          <p style={{ ...p, margin: "0 0 8px" }}>
            각 위험 점수·모델과 트윈 구성을 <b>논문 형태</b>(초록·배경·방법[수식/변수]·검증[worked example]·트윈 구현·임상 해석·한계·참고문헌)로
            상세화한 문서입니다. 계수·컷오프는 전부 권위 출처에서 전사(날조 없음)했으며, 문서 우측 상단 <b>「📄 PDF로 저장」</b>으로 인쇄·PDF 저장이 가능합니다.
          </p>
          <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
            <a href="/clinical-papers.html" target="_blank" rel="noopener noreferrer"
              style={{ ...tag("var(--link)", "#fff"), background: "var(--link)", textDecoration: "none", fontWeight: 600 }}>
              논문집 열기 →
            </a>
            <a href="/clinical-papers.html" target="_blank" rel="noopener noreferrer"
              style={{ ...tag("var(--el)", "var(--link)"), textDecoration: "none", fontWeight: 600 }}>
              📄 PDF 저장
            </a>
            <span style={{ font: "var(--t-cap)", color: "var(--fg-3)" }}>
              정본: <code style={{ font: "var(--t-cap)", background: "var(--bg-elev)", padding: "1px 6px", borderRadius: 5 }}>docs/04-report/clinical-papers/</code> (도메인별 8편)
            </span>
          </div>
        </div>
        <div style={{ overflowX: "auto" }}>
          <table style={{ borderCollapse: "collapse", width: "100%", minWidth: 620 }}>
            <thead><tr><th style={th}>도메인</th><th style={th}>점수·모델</th><th style={th}>권위 출처</th></tr></thead>
            <tbody>
              {ALGOS.map((a) => (
                <tr key={a.dom}>
                  <td style={{ ...td, fontWeight: 600, color: "var(--fg)", whiteSpace: "nowrap" }}>{a.dom}</td>
                  <td style={td}>{a.scores}</td>
                  <td style={{ ...td, font: "var(--t-cap)" }}>{a.src}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p style={{ ...p, color: "var(--fg-3)", marginTop: 10 }}>
          ※ 모든 계수·컷오프는 권위 출처 전사(날조 금지)·worked example 재현이 검증 게이트. 참고용 결정지원 · 진단 아님.
        </p>
      </section>

      {/* 배지·검증수준 */}
      <section style={card}>
        <h2 style={h2}><Anchor id="badges">🏷 배지 · 검증수준 읽는 법</Anchor></h2>
        <ul style={{ ...p, paddingLeft: 18, margin: 0 }}>
          <li><b>Provenance(출처) 배지</b> — <i>파생(derived)</i>: 계산된 지표 · <i>AI</i>: AI 생성(참고) · <i>미검증(unverified)</i>: 데모/스캐폴드. 점선 카드는 파생/미검증을 뜻합니다.</li>
          <li><b>검증수준(§7)</b> — <Lvl level="검증" /> 구현+임상 타당도 확인 · <Lvl level="부분" /> 일부만 · <Lvl level="게이트" /> 미활성(데이터/외부 게이트) · <Lvl level="표준" /> 표준 추정식.</li>
          <li><b>위험 밴드 색상</b> — 저(녹)·중(황)·고(적)로 일관 표기. NEWS2·ASCVD 범주 동일 규칙.</li>
        </ul>
      </section>

      {/* 외부 연동 */}
      <section style={card}>
        <h2 style={h2}><Anchor id="integration">🔌 외부 연동</Anchor></h2>
        <ul style={{ ...p, paddingLeft: 18, margin: 0 }}>
          <li><b>HIS(FHIR R4)</b> — 온디맨드 읽기 + RiskAssessment/DocumentReference 기록(AI 플래그·동의·감사).</li>
          <li><b>SMART on FHIR</b> — 임상의별 세션(환자 범위 토큰, IDOR 차단).</li>
          <li><b>CDS Hooks</b> — 진료 컨텍스트에서 Patient-360 진입 카드.</li>
          <li><b>MCP 도구(15종)</b> — 임상 LLM 에이전트가 트윈/HIS를 대화형 질의·기록(내부 전용). 쓰기는 4중 게이트.</li>
        </ul>
      </section>

      {/* 권장 흐름 */}
      <section style={card}>
        <h2 style={h2}><Anchor id="flow">🧭 자주 쓰는 흐름</Anchor></h2>
        <ol style={{ ...p, paddingLeft: 18, margin: 0 }}>
          <li>대시보드 <b>워크리스트</b>에서 악화 위험 환자 선택 →</li>
          <li>환자 <b>의무기록 차트</b>에서 요약·활력(NEWS2)·검사 확인 →</li>
          <li><b>위험평가</b> 탭에서 다모델 심혈관 위험·기여인자 검토 →</li>
          <li><b>의사결정지원</b>에서 치료 What-if(금연·강압 등) 델타 확인 →</li>
          <li><b>인계</b> 탭에서 SBAR 생성 → 필요 시 FHIR 기록(확인 루프).</li>
        </ol>
      </section>

      <p style={{ ...cap, textAlign: "center", marginTop: 24 }}>
        Medical Digital Twin · 문의는 운영팀 · 상세 개요는 프로젝트 문서(00-PROJECT-OVERVIEW) 참고.
      </p>
    </main>
  );
}
