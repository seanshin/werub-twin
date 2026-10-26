"use client";

import { useCallback, useEffect, useState } from "react";
import { Card, EmptyState, Skeleton, ProvenanceBadge, Button, ReferenceTable, Sparkline, type RefBand, type RiskLevel } from "@/components/ui";
import EvidenceDetails from "@/components/chart/EvidenceDetails";

const api = (p: string) => `/api/twin${p}`;

const SUB_META: { key: string; label: string; unit: string; mk: string | null }[] = [
  { key: "respiratory_rate", label: "호흡수", unit: "/min", mk: "respiratoryRate" },
  { key: "spo2", label: "SpO₂", unit: "%", mk: "spo2" },
  { key: "oxygen", label: "산소보충", unit: "", mk: null },
  { key: "systolic_bp", label: "수축기혈압", unit: "mmHg", mk: "systolicBp" },
  { key: "pulse", label: "맥박", unit: "bpm", mk: "heartRate" },
  { key: "temperature", label: "체온", unit: "°C", mk: "temperature" },
  { key: "consciousness", label: "의식(ACVPU)", unit: "", mk: null },
];

const bandLevel = (b?: string | null): RiskLevel =>
  b === "high" ? "high" : b === "medium" ? "med" : b === "low" ? "low" : "none";
const scoreLevel = (s?: number | null): RiskLevel =>
  s == null ? "none" : s >= 3 ? "high" : s >= 1 ? "med" : "low";

function isAssumed(assumed: string[] | undefined, key: string): boolean {
  if (!assumed) return false;
  if (key === "consciousness") return assumed.some((a) => a.startsWith("consciousness"));
  if (key === "oxygen") return assumed.some((a) => a.includes("air") || a.includes("O2"));
  return false;
}

// NEWS2 종합 점수 → 임상 대응(RCP 2017) — 설명 자료
const NEWS2_BANDS: RefBand[] = [
  { key: "0", range: "0점", desc: "낮음", level: "low", mgmt: "최소 12시간마다 관찰. 일상 모니터링." },
  { key: "1–4", range: "1–4점", desc: "낮음", level: "low", mgmt: "최소 4–6시간마다 관찰. 담당 간호사 평가." },
  { key: "단일 3점", range: "한 항목 3점", desc: "중등도(레드플래그)", level: "med", mgmt: "어느 한 항목 3점 — 최소 1시간마다 관찰. 담당의 긴급 검토." },
  { key: "5–6", range: "5–6점", desc: "중등도", level: "med", mgmt: "최소 1시간마다 관찰. 신속대응팀 고려·담당의 긴급 검토." },
  { key: "≥7", range: "≥7점", desc: "높음", level: "high", mgmt: "지속 모니터링. 응급 평가·중환자 대응팀 활성화." },
];
function news2BandKey(total?: number | null, redFlag?: boolean): string | undefined {
  if (total == null) return undefined;
  if (total >= 7) return "≥7";
  if (total >= 5) return "5–6";
  if (redFlag) return "단일 3점";
  if (total >= 1) return "1–4";
  return "0";
}

// 활력 플로우시트 행 정의(정상/위험 범위)
type FlowRow = { key: string; label: string; unit: string; lo?: number; hi?: number; clo?: number; chi?: number; bp?: boolean };
const FLOW: FlowRow[] = [
  { key: "respiratoryRate", label: "호흡수", unit: "", lo: 12, hi: 20, clo: 8, chi: 25 },
  { key: "spo2", label: "SpO₂", unit: "%", lo: 95, clo: 90 },
  { key: "systolicBp", label: "혈압", unit: "", lo: 100, hi: 140, clo: 90, chi: 180, bp: true },
  { key: "heartRate", label: "맥박", unit: "", lo: 50, hi: 100, clo: 40, chi: 130 },
  { key: "temperature", label: "체온", unit: "°C", lo: 36.0, hi: 37.5, clo: 35.0, chi: 39.0 },
];
function cellLevel(v: number | null | undefined, r: FlowRow): RiskLevel {
  if (v == null) return "none";
  if ((r.chi != null && v > r.chi) || (r.clo != null && v < r.clo)) return "high";
  if ((r.hi != null && v > r.hi) || (r.lo != null && v < r.lo)) return "med";
  return "low";
}
function arrow(v: number, r: FlowRow): string {
  if (r.hi != null && v > r.hi) return "↑";
  if (r.lo != null && v < r.lo) return "↓";
  return "";
}
const hhmm = (iso?: string) => (iso || "").slice(11, 16) || "—";

/** 활력 플로우시트 — 시간(가로) × 항목(세로) 시계열 표 + 추세 스파크라인(설계서 §5.3). */
function VitalFlowsheet({ series }: { series: any[] }) {
  const pts = [...series].reverse();             // 최신순 → 오래된→최신
  const lastIdx = pts.length - 1;
  return (
    <Card title={`활력 플로우시트 (${pts.length}시점)`} tier="his" right={<ProvenanceBadge tier="his" />}>
      <div style={{ overflowX: "auto" }}>
        <table style={{ borderCollapse: "collapse", width: "100%", minWidth: 420 }}>
          <thead>
            <tr>
              <th style={{ textAlign: "left", font: "var(--t-cap)", color: "var(--fg-3)", padding: "4px 8px", position: "sticky", left: 0, background: "var(--card)" }}>항목</th>
              {pts.map((p, i) => (
                <th key={i} title={p.measuredAt} className="tnum"
                  style={{ font: "var(--t-cap)", color: i === lastIdx ? "var(--fg)" : "var(--fg-3)", padding: "4px 8px", textAlign: "right", fontWeight: i === lastIdx ? 700 : 400 }}>
                  {hhmm(p.measuredAt)}
                </th>
              ))}
              <th style={{ font: "var(--t-cap)", color: "var(--fg-3)", padding: "4px 8px", textAlign: "center" }}>추세</th>
            </tr>
          </thead>
          <tbody>
            {FLOW.map((r) => {
              const nums = pts.map((p) => (r.key === "systolicBp" ? p.systolicBp : p[r.key]))
                .map((x) => (x == null ? null : Number(x)));
              const valid = nums.filter((x): x is number => x != null);
              const lastLvl = cellLevel(nums[lastIdx], r);
              return (
                <tr key={r.key} style={{ borderTop: "1px solid var(--border)" }}>
                  <td style={{ font: "var(--t-cap)", color: "var(--fg-2)", padding: "6px 8px", position: "sticky", left: 0, background: "var(--card)" }}>{r.label}</td>
                  {pts.map((p, i) => {
                    const v = nums[i];
                    const lvl = cellLevel(v, r);
                    const disp = r.bp ? (p.systolicBp != null ? `${p.systolicBp}/${p.diastolicBp ?? "—"}` : "—") : (v != null ? `${v}${r.unit}` : "—");
                    return (
                      <td key={i} data-level={lvl} className="tnum"
                        style={{ padding: "6px 8px", textAlign: "right", whiteSpace: "nowrap",
                          font: i === lastIdx ? "600 var(--t-body)" : "var(--t-body)",
                          color: lvl === "none" ? "var(--fg-3)" : lvl === "low" ? "var(--fg)" : "var(--lvl)",
                          background: i === lastIdx ? "var(--el)" : "transparent" }}>
                        {disp}{v != null && lvl !== "low" && lvl !== "none" ? ` ${arrow(v, r)}` : ""}
                      </td>
                    );
                  })}
                  <td style={{ padding: "4px 8px", textAlign: "center" }}>
                    <Sparkline points={valid} level={lastLvl} width={56} height={18} />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p style={{ font: "var(--t-cap)", color: "var(--fg-3)", margin: "10px 0 0" }}>
        HIS 활력 시계열(최근 {pts.length}시점·최신 강조) · 정상 범위 밖은 색·↑↓ 표시 · 시각=수집시각(UTC)
      </p>
    </Card>
  );
}

export interface VitalsTabProps { patientId: string }

/** 탭③ 활력·NEWS2 — RCP 분해 + 현재 활력 + 혈역학(설계서 §4.3/§5.3·§5.4). */
export default function VitalsTab({ patientId }: VitalsTabProps) {
  const [d, setD] = useState<any>(null);
  const [state, setState] = useState<"loading" | "ok" | "gate" | "no-vitals" | "error">("loading");

  const load = useCallback(async () => {
    setState("loading");
    try {
      const r = await fetch(api(`/api/v1/organ/ward/${patientId}`)).then((x) => x.json());
      const data = r?.data;
      if (!data || data.status === "error") return setState("error");
      if (data.status === "consent_required") return setState("gate");
      if (!data.measured || data.measured.measuredAt == null) return setState("no-vitals");
      setD(data); setState("ok");
    } catch { setState("error"); }
  }, [patientId]);

  useEffect(() => { load(); }, [load]);

  if (state === "loading") {
    return <Card title="활력·NEWS2"><div style={{ display: "grid", gap: 10 }}>
      <Skeleton height={40} width={120} />{[0, 1, 2, 3].map((i) => <Skeleton key={i} height={18} />)}
    </div></Card>;
  }
  if (state === "gate") return <Card title="활력·NEWS2"><EmptyState kind="gate" action={<Button variant="ghost" onClick={load}>다시 확인</Button>} /></Card>;
  if (state === "no-vitals") return <Card title="활력·NEWS2"><EmptyState kind="no-vitals" /></Card>;
  if (state === "error") return <Card title="활력·NEWS2"><EmptyState kind="error" action={<Button onClick={load}>재시도</Button>} /></Card>;

  const tn = d.twinNews2 || {};
  const sub = tn.subscores || {};
  const m = d.measured || {};
  const series: any[] = d.series || [];
  const lvl = bandLevel(tn.band);
  const hisMismatch = tn.hisAgreement === false;

  return (
    <div style={{ display: "grid", gap: 12 }}>
      {/* NEWS2 분해 */}
      <Card title="NEWS2 (RCP 2017)" tier="derived" right={<ProvenanceBadge tier="derived" />}
        disclaimer="NEWS2 임상 보조 · 진단 아님 · 의식/산소 미입력 시 가정값 표기">
        <div data-level={lvl} style={{ display: "flex", alignItems: "baseline", gap: 12, marginBottom: 12 }}>
          <span className="tnum" style={{ font: "var(--t-display)", color: "var(--lvl)" }}>{tn.total ?? "—"}</span>
          {tn.band && <span style={{ font: "var(--t-cap)", padding: "3px 9px", borderRadius: 999,
            background: "var(--lvl-bg)", color: "var(--lvl)", border: "1px solid var(--lvl-bd)" }}>
            {tn.band === "high" ? "高(긴급 평가)" : tn.band === "medium" ? "中(즉시 검토)" : "低"}</span>}
          {tn.redFlag && <span style={{ font: "var(--t-cap)", color: "var(--risk-high)" }}>⚠ 단일 3점 항목 — 임상 검토</span>}
        </div>
        {hisMismatch && (
          <p style={{ font: "var(--t-cap)", color: "var(--warn)", margin: "0 0 10px" }}>
            ⚠ HIS NEWS2({d.news2Score})와 상이(트윈 {tn.total}) — 입력/시점 차이 확인
          </p>
        )}
        <div style={{ display: "grid", gap: 6 }}>
          {SUB_META.map(({ key, label, unit, mk }) => {
            const s = sub[key];
            if (s == null) return null;
            const sl = scoreLevel(s);
            const measured = mk ? m[mk] : null;
            const assumed = isAssumed(tn.assumed, key);
            return (
              <div key={key} data-level={sl} style={{ display: "grid", gridTemplateColumns: "104px 88px 1fr 34px", alignItems: "center", gap: 8 }}>
                <span style={{ font: "var(--t-cap)", color: "var(--fg-2)" }}>{label}</span>
                <span className="tnum" style={{ font: "var(--t-cap)", color: assumed ? "var(--warn)" : "var(--fg)" }}>
                  {measured != null ? `${measured}${unit}` : assumed ? "▢[가정]" : "—"}
                </span>
                <span style={{ height: 6, borderRadius: 999, background: "var(--el)", overflow: "hidden" }}>
                  <span style={{ display: "block", height: "100%", width: `${(s / 3) * 100}%`, background: "var(--lvl)", borderRadius: 999 }} />
                </span>
                <span className="tnum" style={{ font: "var(--t-cap)", color: "var(--lvl)", textAlign: "right" }}>+{s}</span>
              </div>
            );
          })}
        </div>
        <ReferenceTable
          caption="NEWS2 종합 점수 → 임상 대응 (RCP 2017)"
          bands={NEWS2_BANDS}
          currentKey={news2BandKey(tn.total, tn.redFlag)}
          currentLabel="현 점수대"
          source="RCP National Early Warning Score 2 (2017) · 임상 보조 · 진단 아님"
        />
        <div style={{ marginTop: 8 }}><EvidenceDetails keys={["news2"]} paper="05-early-warning" /></div>
      </Card>

      {/* 활력 플로우시트(시계열) — 2시점 이상일 때 */}
      {series.length >= 2 && <VitalFlowsheet series={series} />}

      {/* 현재 활력 + 혈역학 */}
      <div style={{ display: "grid", gap: 12, gridTemplateColumns: "repeat(auto-fit,minmax(240px,1fr))" }}>
        <Card title="현재 활력" tier="his" right={<ProvenanceBadge tier="his" />}>
          <div className="tnum" style={{ display: "grid", gap: 4, font: "var(--t-body)" }}>
            <div>맥박 <b>{m.heartRate ?? "—"}</b> · 혈압 <b>{m.systolicBp ?? "—"}/{m.diastolicBp ?? "—"}</b></div>
            <div>SpO₂ <b>{m.spo2 ?? "—"}%</b> · 호흡 <b>{m.respiratoryRate ?? "—"}</b> · 체온 <b>{m.temperature ?? "—"}°C</b></div>
          </div>
          <p style={{ font: "var(--t-cap)", color: "var(--fg-3)", margin: "10px 0 0" }}>
            ⏱ {m.measuredAt || "—"} · 이전 측정 {d.vitalsCount ?? 0}건{m.isAbnormal ? " · ⚠ 비정상 포함" : ""}
          </p>
        </Card>
        {d.twin && (
          <Card title="혈역학 보정" tier="derived" right={<ProvenanceBadge tier="derived" />}>
            <div className="tnum" style={{ display: "grid", gap: 4, font: "var(--t-body)" }}>
              <div>MAP <b>{d.twin.map ?? "—"}</b> mmHg · 수축 <b>{d.twin.systolic ?? "—"}</b> / 이완 <b>{d.twin.diastolic ?? "—"}</b></div>
            </div>
            {d.cardiac_ap?.band && (() => {
              const ca = d.cardiac_ap;
              const c = ca.band === "high" ? "var(--risk-high)" : ca.band === "caution" ? "var(--risk-med)" : "var(--risk-low)";
              const bg = ca.band === "high" ? "var(--risk-high-bg)" : ca.band === "caution" ? "var(--risk-med-bg)" : "var(--risk-low-bg)";
              const label = ca.band === "high" ? "취약" : ca.band === "caution" ? "주의" : "안정";
              return (
                <div style={{ marginTop: 10, padding: "10px 12px", borderRadius: 10, background: bg, border: `1px solid ${c}` }}>
                  <div style={{ font: "var(--t-cap)", color: c, fontWeight: 700, marginBottom: 4 }}>
                    ⚡ 전기생리 안정성: {label}{ca.alternans ? " · 교대맥" : ""}
                  </div>
                  <div className="tnum" style={{ font: "var(--t-cap)", color: "var(--fg-2)" }}>
                    capture <b>{ca.capture_ratio ?? "—"}</b> · APD90 <b>{ca.apd90_ms ?? "—"}</b>ms · 확장기간격 <b>{ca.diastolic_interval_ms ?? "—"}</b>ms
                  </div>
                  {ca.note && <div style={{ font: "var(--t-cap)", color: "var(--fg-3)", marginTop: 4 }}>{ca.note}</div>}
                </div>
              );
            })()}
            <p style={{ font: "var(--t-cap)", color: "var(--fg-3)", margin: "10px 0 0" }}>
              0D 심혈관 + Luo-Rudy 1991 이온 모델 캘리브 · {d.cardiac_ap?.disclaimer || "참고용"}
            </p>
          </Card>
        )}
      </div>
    </div>
  );
}
