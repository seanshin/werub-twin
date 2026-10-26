"use client";

import { useCallback, useEffect, useState } from "react";
import { Card, EmptyState, Skeleton, ProvenanceBadge, ReferenceTable, Sparkline, type RefBand, type RiskLevel } from "@/components/ui";

const api = (p: string) => `/api/twin${p}`;

type Flag = "" | "↑" | "↓";
interface Lab { label: string; value: number | null; unit: string; flag: Flag; level: RiskLevel; ref: string }

function lab(label: string, value: any, unit: string, opts: { hi?: number; hiHigh?: number; lo?: number; ref: string }): Lab {
  const v = value == null ? null : Number(value);
  let flag: Flag = "", level: RiskLevel = "low";
  if (v != null) {
    if (opts.hiHigh != null && v >= opts.hiHigh) { flag = "↑"; level = "high"; }
    else if (opts.hi != null && v >= opts.hi) { flag = "↑"; level = "med"; }
    else if (opts.lo != null && v < opts.lo) { flag = "↓"; level = "med"; }
  } else level = "none";
  return { label, value: v, unit, flag, level, ref: opts.ref };
}

function LabRow({ l }: { l: Lab }) {
  return (
    <div data-level={l.level} style={{ display: "grid", gridTemplateColumns: "1fr auto", alignItems: "baseline", gap: 8, padding: "6px 0", borderBottom: "1px solid var(--border)" }}>
      <span style={{ color: "var(--fg-2)", font: "var(--t-cap)" }}>{l.label} <span style={{ color: "var(--fg-3)" }}>({l.ref})</span></span>
      <span className="tnum" style={{ font: "var(--t-num)", color: l.value == null ? "var(--fg-3)" : "var(--lvl)" }}>
        {l.value ?? "—"}{l.value != null ? ` ${l.unit}` : ""} {l.flag}
      </span>
    </div>
  );
}

function CkdGauge({ egfr, stage }: { egfr: number; stage?: string | null }) {
  // G1≥90, G2 60-89, G3a 45-59, G3b 30-44, G4 15-29, G5<15
  const segs = ["G1", "G2", "G3a", "G3b", "G4", "G5"];
  const cur = (stage || "").toUpperCase();
  const idx = segs.findIndex((s) => cur.includes(s.toUpperCase()));
  const lvl: RiskLevel = idx >= 4 ? "high" : idx >= 2 ? "med" : idx >= 0 ? "low" : "none";
  return (
    <div data-level={lvl} style={{ display: "grid", gap: 6 }}>
      <div style={{ display: "flex", alignItems: "baseline", gap: 8 }}>
        <span className="tnum" style={{ font: "var(--t-h1)", color: "var(--lvl)" }}>eGFR {egfr}</span>
        {stage && <span style={{ font: "var(--t-cap)", color: "var(--lvl)" }}>CKD {stage}</span>}
      </div>
      <div style={{ display: "flex", gap: 3 }}>
        {segs.map((s, i) => (
          <span key={s} style={{ flex: 1, textAlign: "center", font: "10px var(--font)",
            padding: "3px 0", borderRadius: 4, color: i === idx ? "var(--bg)" : "var(--fg-3)",
            background: i === idx ? "var(--lvl)" : "var(--el)", fontWeight: i === idx ? 700 : 400 }}>{s}</span>
        ))}
      </div>
    </div>
  );
}

// KDIGO GFR 단계 기준(설명 자료) — 공용 ReferenceTable로 정렬
const KDIGO_BANDS: RefBand[] = [
  { key: "G1", range: "≥90", desc: "정상 또는 높음", level: "low", mgmt: "신손상 표지자(알부민뇨 등) 동반 시 CKD로 분류. 위험인자(혈압·혈당) 관리·연 1회 추적." },
  { key: "G2", range: "60–89", desc: "경도 저하", level: "low", mgmt: "신손상 표지자 동반 시 CKD. 진행 위험인자 관리·연 1회 추적." },
  { key: "G3a", range: "45–59", desc: "경도–중등도 저하", level: "med", mgmt: "신장내과 의뢰 고려. 신독성 약물·조영제 주의 및 용량 조절. 약 6개월마다 추적." },
  { key: "G3b", range: "30–44", desc: "중등도–중증 저하", level: "med", mgmt: "신장내과 관리 권장. 빈혈·골대사·대사성 산증 평가. 약 3–6개월마다 추적." },
  { key: "G4", range: "15–29", desc: "중증 저하", level: "high", mgmt: "신장내과 집중 관리. 신대체요법(투석/이식) 교육·준비. 약 1–3개월마다 추적." },
  { key: "G5", range: "<15", desc: "신부전", level: "high", mgmt: "신부전 단계. 투석·이식 등 신대체요법이 필요." },
];
const ALBUMINURIA = (
  <div>
    <div style={{ font: "var(--t-cap)", color: "var(--fg-3)", marginBottom: 4 }}>알부민뇨(A) 병행 평가 — GFR과 함께 위험 층화</div>
    <div style={{ display: "flex", gap: 8, flexWrap: "wrap", font: "var(--t-cap)", color: "var(--fg-2)" }}>
      {["A1 <30 정상–경도", "A2 30–300 중등도", "A3 >300 중증 (mg/g)"].map((t) => (
        <span key={t} style={{ padding: "3px 9px", borderRadius: 999, background: "var(--el)", border: "1px solid var(--border)" }}>{t}</span>
      ))}
    </div>
  </div>
);

// HbA1c 해석(설명 자료)
const HBA1C_BANDS: RefBand[] = [
  { key: "정상", range: "<5.7%", desc: "정상 혈당", level: "low" },
  { key: "전당뇨", range: "5.7–6.4%", desc: "당뇨 전단계 — 생활습관 개선·추적", level: "med", mgmt: "체중·운동·식이 관리로 진행 예방. 6–12개월 추적." },
  { key: "당뇨", range: "≥6.5%", desc: "당뇨병 진단 기준", level: "high", mgmt: "혈당 관리 목표 설정(일반 <7%). 합병증(신장·망막·신경) 선별. 약물·생활습관 병행." },
];
function hba1cKey(v?: number | null): string | undefined {
  if (v == null) return undefined;
  return v >= 6.5 ? "당뇨" : v >= 5.7 ? "전당뇨" : "정상";
}

// 검사 시계열 — 분석물질별 정상/위험 임계
const LAB_TH: Record<string, { lo?: number; hi?: number; clo?: number; chi?: number }> = {
  hba1c: { hi: 5.7, chi: 6.5 },
  ldl: { hi: 130, chi: 160 },
  hdl: { lo: 40, clo: 30 },
  total_chol: { hi: 200, chi: 240 },
  triglyceride: { hi: 150, chi: 200 },
  creatinine: { hi: 1.3, chi: 2.0 },
  egfr: { lo: 60, clo: 30 },
};
function labLevel(key: string, v: number | null | undefined): RiskLevel {
  if (v == null) return "none";
  const t = LAB_TH[key];
  if (!t) return "low";
  if ((t.chi != null && v > t.chi) || (t.clo != null && v < t.clo)) return "high";
  if ((t.hi != null && v > t.hi) || (t.lo != null && v < t.lo)) return "med";
  return "low";
}
const mmdd = (d?: string) => (d || "").slice(5).replace("-", "/") || "—";

/** 검사 플로우시트 — 분석물질(세로) × 일자(가로) 시계열 표 + 추세(설계서 §5.3 검사판). */
function LabFlowsheet({ analytes, dates, demo }: { analytes: any[]; dates: string[]; demo?: boolean }) {
  const cols = dates.slice(-8);                 // 최근 8일
  const lastDate = cols[cols.length - 1];
  return (
    <Card title={`검사 플로우시트 (${cols.length}회)`} tier="his"
      right={demo
        ? <span style={{ font: "600 11px var(--font)", padding: "2px 8px", borderRadius: 999, color: "var(--warn)", border: "1px solid var(--risk-med-bd)", background: "var(--risk-med-bg)" }}>⚠ 데모 이력(합성)</span>
        : <ProvenanceBadge tier="his" />}>
      <div style={{ overflowX: "auto" }}>
        <table style={{ borderCollapse: "collapse", width: "100%", minWidth: 460 }}>
          <thead>
            <tr>
              <th style={{ textAlign: "left", font: "var(--t-cap)", color: "var(--fg-3)", padding: "4px 8px", position: "sticky", left: 0, background: "var(--card)" }}>검사</th>
              {cols.map((d) => (
                <th key={d} className="tnum" style={{ font: "var(--t-cap)", color: d === lastDate ? "var(--fg)" : "var(--fg-3)", padding: "4px 8px", textAlign: "right", fontWeight: d === lastDate ? 700 : 400 }}>{mmdd(d)}</th>
              ))}
              <th style={{ font: "var(--t-cap)", color: "var(--fg-3)", padding: "4px 8px", textAlign: "center" }}>추세</th>
            </tr>
          </thead>
          <tbody>
            {analytes.map((a) => {
              const byDate: Record<string, number> = Object.fromEntries(a.points.map((p: any) => [p.date, p.value]));
              const sparkVals = cols.map((d) => byDate[d]).filter((x) => x != null).map((x) => Number(Number(x).toFixed(2)));
              const lastVal = byDate[lastDate];
              return (
                <tr key={a.key} style={{ borderTop: "1px solid var(--border)" }}>
                  <td style={{ font: "var(--t-cap)", color: "var(--fg-2)", padding: "6px 8px", position: "sticky", left: 0, background: "var(--card)", whiteSpace: "nowrap" }}>
                    {a.label} <span style={{ color: "var(--fg-3)" }}>({a.ref})</span>
                  </td>
                  {cols.map((d) => {
                    const raw = byDate[d];
                    const v = raw == null ? null : Number(raw);
                    const lvl = labLevel(a.key, v);
                    return (
                      <td key={d} data-level={lvl} className="tnum"
                        style={{ padding: "6px 8px", textAlign: "right", whiteSpace: "nowrap",
                          font: d === lastDate ? "600 var(--t-body)" : "var(--t-body)",
                          color: lvl === "none" ? "var(--fg-3)" : lvl === "low" ? "var(--fg)" : "var(--lvl)",
                          background: d === lastDate ? "var(--el)" : "transparent" }}>
                        {v == null ? "—" : Number(v.toFixed(a.key === "hba1c" ? 1 : 0))}
                      </td>
                    );
                  })}
                  <td style={{ padding: "4px 8px", textAlign: "center" }}>
                    <Sparkline points={sparkVals} level={labLevel(a.key, lastVal)} width={56} height={18} />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p style={{ font: "var(--t-cap)", color: "var(--fg-3)", margin: "10px 0 0" }}>
        HIS Observation 이력(일자별 최신값·최근 {cols.length}회) · eGFR은 크레아티닌 파생 · 정상범위 밖 강조 · 참고용
        {demo ? " · ⚠ 과거 시점은 데모용 합성 데이터(실 검사 아님)" : ""}
      </p>
    </Card>
  );
}

export interface LabsTabProps { base: any | null; patientId?: string; loading?: boolean }

/** 탭④ 검사 — 위험엔진 입력 원자료(지질·당대사·신장) + 참조범위 + CKD 스테이징(설계서 §4.4). */
export default function LabsTab({ base, patientId, loading }: LabsTabProps) {
  const [labsTs, setLabsTs] = useState<any>(null);   // 검사 시계열(lazy)
  const load = useCallback(async () => {
    if (!patientId) return;
    try {
      const r = await fetch(api(`/api/v1/patients/${patientId}/labs`)).then((x) => x.json());
      setLabsTs(r?.data || null);
    } catch { /* noop */ }
  }, [patientId]);
  useEffect(() => { load(); }, [load]);

  if (loading) return <Card title="검사결과"><div style={{ display: "grid", gap: 8 }}>{[0, 1, 2, 3, 4].map((i) => <Skeleton key={i} height={20} />)}</div></Card>;
  const inp = base?.inputs;
  if (!inp) return <Card title="검사결과"><EmptyState kind="empty" desc="HIS-FHIR 검사 결과가 없습니다." /></Card>;

  const lipids = [
    lab("LDL 콜레스테롤", inp.ldl, "mg/dL", { hi: 130, hiHigh: 160, ref: "<130" }),
    lab("HDL 콜레스테롤", inp.hdl, "mg/dL", { lo: 40, ref: "≥40" }),
    lab("총 콜레스테롤", inp.total_chol, "mg/dL", { hi: 200, hiHigh: 240, ref: "<200" }),
  ];
  const metabolic = [
    lab("HbA1c", inp.hba1c, "%", { hi: 5.7, hiHigh: 6.5, ref: "<5.7" }),
  ];
  const renal = [
    lab("크레아티닌", inp.creatinine, "mg/dL", { hi: 1.3, hiHigh: 2.0, ref: "0.7–1.3" }),
  ];

  return (
    <div style={{ display: "grid", gap: 12 }}>
      <Card title="검사결과" tier="his" right={<ProvenanceBadge tier="his" />}
        disclaimer="HIS-FHIR 온디맨드 조회 · 위험엔진 입력과 동일 원자료">
        <div style={{ display: "grid", gap: 14, gridTemplateColumns: "repeat(auto-fit,minmax(240px,1fr))" }}>
          <div>
            <div style={{ font: "var(--t-cap)", color: "var(--fg-3)", marginBottom: 4 }}>지질</div>
            {lipids.map((l) => <LabRow key={l.label} l={l} />)}
          </div>
          <div>
            <div style={{ font: "var(--t-cap)", color: "var(--fg-3)", marginBottom: 4 }}>당대사 {inp.diabetes ? "· 당뇨" : ""}</div>
            {metabolic.map((l) => <LabRow key={l.label} l={l} />)}
            <div style={{ font: "var(--t-cap)", color: "var(--fg-3)", margin: "10px 0 4px" }}>신장</div>
            {renal.map((l) => <LabRow key={l.label} l={l} />)}
          </div>
        </div>
      </Card>

      {/* 검사 시계열 플로우시트 — 이력 1일 이상이면 표시(단일 시점도 표로) */}
      {labsTs?.analytes?.length > 0 && (labsTs.dates?.length || 0) >= 1 && (
        <LabFlowsheet analytes={labsTs.analytes} dates={labsTs.dates} demo={labsTs.demoAugmented} />
      )}

      {base.egfr != null && (
        <Card title="신기능 스테이징 (KDIGO)" tier="derived" right={<ProvenanceBadge tier="derived" />}>
          <CkdGauge egfr={base.egfr} stage={base.ckdStage} />
          <ReferenceTable
            caption="KDIGO GFR 단계 기준 (mL/min/1.73m²)"
            bands={KDIGO_BANDS}
            currentKey={base.ckdStage}
            currentLabel="현 단계"
            extra={ALBUMINURIA}
            source="산출: CKD-EPI 2021(크레아티닌 유래) · 분류: KDIGO CKD GFR 단계 · 참고용 · 진단 아님"
          />
        </Card>
      )}

      {inp.hba1c != null && (
        <Card title="당대사 해석 (HbA1c)" tier="derived" right={<ProvenanceBadge tier="derived" />}>
          <ReferenceTable
            caption="HbA1c 판정 기준 (ADA)"
            bands={HBA1C_BANDS}
            currentKey={hba1cKey(inp.hba1c)}
            currentLabel="현 수치"
            source="기준: ADA 당뇨병 진단 · 목표는 환자별 개별화 · 참고용 · 진단 아님"
          />
        </Card>
      )}
    </div>
  );
}
