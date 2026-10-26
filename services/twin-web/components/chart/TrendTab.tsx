"use client";

import { useCallback, useEffect, useState } from "react";
import { Card, EmptyState, Skeleton, ProvenanceBadge, ReferenceTable, Button, type RefBand, type RiskLevel } from "@/components/ui";

// 위험 기울기 해석(설명 자료)
const SLOPE_BANDS: RefBand[] = [
  { key: "호전", range: "≤ −0.01/일", desc: "위험 감소 추세", level: "low", mgmt: "현 관리 유지. 호전 요인 확인·지속." },
  { key: "안정", range: "−0.01 ~ +0.01", desc: "변화 미미", level: "low", mgmt: "정기 모니터링 유지." },
  { key: "경미 악화", range: "+0.01 ~ +0.03", desc: "상승 추세", level: "med", mgmt: "악화 요인 점검·모니터링 빈도 상향 고려." },
  { key: "악화", range: "> +0.03/일", desc: "뚜렷한 악화", level: "high", mgmt: "원인 평가·중재 검토. 문제목록에 모니터링 문제로 승격." },
];
function slopeBandKey(slope?: number | null): string | undefined {
  if (slope == null) return undefined;
  if (slope > 0.03) return "악화";
  if (slope > 0.01) return "경미 악화";
  if (slope < -0.01) return "호전";
  return "안정";
}

const api = (p: string) => `/api/twin${p}`;

function TrajectoryChart({ points }: { points: { ts: string; riskScore: number | null }[] }) {
  const vals = points.map((p) => p.riskScore).filter((v): v is number => v != null);
  if (vals.length < 2) return <EmptyState kind="empty" desc="추세 산출에 필요한 시점(2개+)이 부족합니다." />;
  const W = 560, H = 130, pad = 8;
  const min = Math.min(...vals, 0), max = Math.max(...vals, 1);
  const span = max - min || 1;
  const xs = points.filter((p) => p.riskScore != null);
  const dx = (W - pad * 2) / (xs.length - 1);
  const x = (i: number) => pad + i * dx;
  const y = (v: number) => H - pad - ((v - min) / span) * (H - pad * 2);
  const line = xs.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p.riskScore!).toFixed(1)}`).join(" ");
  const last = xs[xs.length - 1].riskScore!;
  const lvl: RiskLevel = last >= 0.6 ? "high" : last >= 0.4 ? "med" : "low";
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%" height={H} data-level={lvl} role="img" aria-label="위험점수 종단 추세">
      {[0.4, 0.6].map((t) => t > min && t < max && (
        <line key={t} x1={pad} x2={W - pad} y1={y(t)} y2={y(t)} stroke="var(--border)" strokeDasharray="3 3" />
      ))}
      <path d={`${line} L${x(xs.length - 1)},${H - pad} L${pad},${H - pad} Z`} fill="var(--lvl-bg)" />
      <path d={line} fill="none" stroke="var(--lvl)" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" />
      {xs.map((p, i) => <circle key={i} cx={x(i)} cy={y(p.riskScore!)} r={i === xs.length - 1 ? 4 : 2.5} fill="var(--lvl)" />)}
    </svg>
  );
}

type WbState = { kind: "ok" | "consent" | "smart" | "error"; msg: string } | null;

/** 경과기록 SOAP 에디터 — SBAR 자동 초안(편집) + HIS write-back 저장. */
function SoapEditor({ patientId }: { patientId: string }) {
  const [v, setV] = useState({ S: "", O: "", A: "", P: "" });
  const [loaded, setLoaded] = useState(false);
  const [saving, setSaving] = useState(false);
  const [wb, setWb] = useState<WbState>(null);

  const save = async () => {
    setSaving(true); setWb(null);
    try {
      const r = await fetch(api(`/api/v1/patients/${patientId}/writeback/soap`), {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(v),
      }).then((x) => x.json());
      if (r?.data?.written) setWb({ kind: "ok", msg: `차트에 저장되었습니다(WeRU.B 표시·감사 기록)${r.data.id ? ` · ID ${r.data.id}` : ""}.` });
      else if (r?.data?.status === "consent_required") setWb({ kind: "consent", msg: "환자 동의가 확인되지 않아 저장할 수 없습니다." });
      else if (r?.error?.code === "SMART_SESSION_REQUIRED") setWb({ kind: "smart", msg: "SMART 세션 필요 — 차트에서 다시 진입(환자별 토큰)." });
      else if (r?.error?.code === "EMPTY_SOAP") setWb({ kind: "error", msg: "SOAP 내용이 비어 있습니다." });
      else setWb({ kind: "error", msg: r?.error?.message || "저장 실패" });
    } catch { setWb({ kind: "error", msg: "저장 실패" }); }
    finally { setSaving(false); }
  };
  useEffect(() => {
    let on = true;
    fetch(api(`/api/v1/patients/${patientId}/handoff`)).then((x) => x.json()).then((r) => {
      if (!on) return;
      const s = r?.data?.sbar;
      if (s) setV({ S: s.S || "", O: s.B || "", A: s.A || "", P: s.R || "" });
      setLoaded(true);
    }).catch(() => on && setLoaded(true));
    return () => { on = false; };
  }, [patientId]);
  const rows: [keyof typeof v, string][] = [
    ["S", "S — 주관적/상황 (Subjective)"], ["O", "O — 객관적 (Objective)"],
    ["A", "A — 평가 (Assessment)"], ["P", "P — 계획 (Plan)"],
  ];
  const copy = () => navigator.clipboard?.writeText(rows.map(([k]) => `${k}: ${v[k]}`).join("\n"));
  return (
    <Card title="경과기록 (SOAP)" tier="derived" right={<ProvenanceBadge tier="derived" />}
      disclaimer="SBAR 자동 초안 · 임상의 검토·편집 후 차트 저장 · 진단 확정 아님">
      {!loaded ? <Skeleton height={140} /> : (
        <div style={{ display: "grid", gap: 10 }}>
          {rows.map(([k, label]) => (
            <label key={k} style={{ display: "grid", gap: 4 }}>
              <span style={{ font: "var(--t-cap)", color: "var(--link)", fontWeight: 600 }}>{label}</span>
              <textarea value={v[k]} onChange={(e) => setV((p) => ({ ...p, [k]: e.target.value }))} rows={k === "S" ? 2 : 3}
                style={{ font: "var(--t-body)", color: "var(--fg)", background: "var(--el)", border: "1px solid var(--border)",
                  borderRadius: 8, padding: "8px 10px", resize: "vertical", width: "100%", boxSizing: "border-box" }} />
            </label>
          ))}
          <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
            <Button variant="primary" busy={saving} onClick={save}>📤 차트에 저장</Button>
            <Button onClick={copy}>📋 복사</Button>
            <span style={{ flex: 1 }} />
            <span style={{ font: "var(--t-cap)", color: "var(--fg-3)" }}>per-user SMART·WeRU.B 표시·감사</span>
          </div>
          {wb && (() => {
            const m = { ok: ["var(--ok)", "var(--risk-low-bg)", "var(--risk-low-bd)", "✅"],
              consent: ["var(--warn)", "var(--risk-med-bg)", "var(--risk-med-bd)", "🔒"],
              smart: ["var(--warn)", "var(--risk-med-bg)", "var(--risk-med-bd)", "🔑"],
              error: ["var(--err)", "var(--risk-high-bg)", "var(--risk-high-bd)", "⚠"] }[wb.kind];
            return <div role="status" style={{ padding: "8px 12px", borderRadius: 8, background: m[1], border: `1px solid ${m[2]}`, color: m[0], font: "var(--t-cap)" }}>{m[3]} {wb.msg}</div>;
          })()}
        </div>
      )}
    </Card>
  );
}

export interface TrendTabProps { patientId: string }

/** 탭⑧ 경과·추세 — 위험 종단 궤적(기울기·악화) + SOAP 초안 안내(설계서 §4.8). */
export default function TrendTab({ patientId }: TrendTabProps) {
  const [d, setD] = useState<any>(null);
  const [state, setState] = useState<"loading" | "ok" | "empty" | "error">("loading");

  const load = useCallback(async () => {
    setState("loading");
    try {
      const r = await fetch(api(`/api/v1/patients/${patientId}/trend`)).then((x) => x.json());
      const data = r?.data;
      if (!data) return setState("error");
      if (!data.points?.length) { setD(data); return setState("empty"); }
      setD(data); setState("ok");
    } catch { setState("error"); }
  }, [patientId]);

  useEffect(() => { load(); }, [load]);

  if (state === "loading") return <Card title="경과·추세"><Skeleton height={130} /></Card>;
  if (state === "error") return <Card title="경과·추세"><EmptyState kind="error" /></Card>;
  if (state === "empty") return <Card title="경과·추세"><EmptyState kind="empty" desc="종단 추세에 필요한 인제스트 시점이 아직 없습니다." /></Card>;

  const traj = d.trajectory;
  const det = traj?.deteriorating;
  const slope = traj?.slopePerDay;
  const sev = traj?.severity;
  const arrow = slope == null ? "→" : slope > 0.001 ? "↗" : slope < -0.001 ? "↘" : "→";
  const trendColor = det ? "var(--risk-high)" : slope != null && slope < 0 ? "var(--risk-low)" : "var(--fg-2)";

  return (
    <div style={{ display: "grid", gap: 12 }}>
      <Card title="위험 종단 추세" tier="derived" right={<ProvenanceBadge tier="derived" />}
        disclaimer="트윈 파생위험 종단(인제스트 시점별 누적·비PHI) · 진단 아님">
        <div style={{ display: "flex", alignItems: "baseline", gap: 10, marginBottom: 8 }}>
          <span style={{ font: "var(--t-h1)", color: trendColor }}>
            {arrow} {det ? "악화" : slope != null && slope < 0 ? "호전" : "안정"}
          </span>
          {slope != null && <span className="tnum" style={{ font: "var(--t-cap)", color: "var(--fg-2)" }}>
            {slope > 0 ? "+" : ""}{slope}/일{sev ? ` · ${sev}` : ""}</span>}
          <span style={{ flex: 1 }} />
          <span className="tnum" style={{ font: "var(--t-cap)", color: "var(--fg-3)" }}>{d.points.length}개 시점</span>
        </div>
        <TrajectoryChart points={d.points} />
        {traj == null && <p style={{ font: "var(--t-cap)", color: "var(--fg-3)", margin: "8px 0 0" }}>궤적 미적용(시점 부족 또는 riskScore 부재).</p>}
        <ReferenceTable
          caption="위험 기울기 해석 (24h EWMA)"
          bands={SLOPE_BANDS}
          currentKey={slopeBandKey(slope)}
          currentLabel="현 추세"
          source="EWMA 가중 24시간 기울기 · 트윈 파생·비PHI · 진단 아님"
        />
      </Card>

      <SoapEditor patientId={patientId} />
    </div>
  );
}
