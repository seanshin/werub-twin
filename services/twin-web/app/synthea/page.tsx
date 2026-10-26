"use client";

import { useEffect, useState } from "react";

const api = (p: string) => `/api/twin${p}`;

function TrendChart({ points }: { points: any[] }) {
  if (!points?.length) return null;
  const w = 680, h = 220, pad = 36;
  const xs = points.map((_, i) => pad + (i / Math.max(1, points.length - 1)) * (w - 2 * pad));
  const line = (key: string, color: string, max: number) => {
    const pts = points.map((p, i) => p[key] != null ? `${xs[i]},${h - pad - (p[key] / max) * (h - 2 * pad)}` : null).filter(Boolean).join(" ");
    return <polyline points={pts} fill="none" stroke={color} strokeWidth={2} />;
  };
  return (
    <svg viewBox={`0 0 ${w} ${h}`} style={{ width: "100%", background: "var(--bg)", borderRadius: 8 }}>
      {line("hba1c", "var(--risk-med)", 12)}
      {line("ascvd", "var(--risk-high)", 20)}
      {points.map((p, i) => <text key={i} x={xs[i]} y={h - 8} fill="var(--fg-3)" fontSize="9" textAnchor="middle">{p.date?.slice(0, 4)}</text>)}
      <text x={pad} y={16} fill="var(--risk-med)" fontSize="11">HbA1c (max12)</text>
      <text x={pad + 110} y={16} fill="var(--risk-high)" fontSize="11">ASCVD% (max20)</text>
    </svg>
  );
}

export default function SyntheaPage() {
  const [patients, setPatients] = useState<any[]>([]);
  const [sel, setSel] = useState<any>(null);
  const [traj, setTraj] = useState<any>(null);

  useEffect(() => {
    fetch(api("/api/v1/synthea/patients")).then((r) => r.json()).then((j) => setPatients(j?.data || [])).catch(() => {});
  }, []);

  async function load(p: any) {
    setSel(p); setTraj(null);
    const r = await fetch(api(`/api/v1/synthea/patients/${p.file}/trajectory`)).then((x) => x.json());
    setTraj(r?.data);
  }

  const card: React.CSSProperties = { background: "var(--card)", borderRadius: 12, padding: 18, border: "1px solid var(--border)", marginBottom: 14 };

  return (
    <main style={{ maxWidth: 900, margin: "0 auto", padding: 24, fontFamily: "system-ui" }}>
      <h1>📈 종단 위험 궤적 (Synthea 합성 코호트)</h1>
      <p style={{ color: "var(--fg-2)", marginTop: -8 }}>
        수년치 합성 FHIR → 시점별 위험 투영(P5-1 시계열 검증) · 비PHI · <a href="/" style={{ color: "var(--link)" }}>← 대시보드</a>
      </p>

      <div style={card}>
        <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
          {patients.map((p) => (
            <button key={p.file} onClick={() => load(p)}
              style={{ padding: "5px 11px", borderRadius: 14, border: 0, cursor: "pointer", fontSize: 12,
                background: sel?.file === p.file ? "var(--link)" : "var(--el)", color: "var(--fg)" }}>
              {p.name?.split(" ")[0]} ({p.gender?.[0]}, {p.birthDate?.slice(0, 4)})
            </button>
          ))}
        </div>
      </div>

      {traj && (
        <div style={card}>
          <h3 style={{ marginTop: 0 }}>{traj.patient?.name} · {traj.points.length}시점</h3>
          <TrendChart points={traj.points} />
          <table style={{ width: "100%", fontSize: 12, marginTop: 10, borderCollapse: "collapse" }}>
            <thead><tr style={{ color: "var(--fg-2)", textAlign: "left" }}><th>날짜</th><th>나이</th><th>HbA1c</th><th>eGFR</th><th>ASCVD%</th><th>위험</th></tr></thead>
            <tbody>
              {traj.points.map((p: any, i: number) => (
                <tr key={i} style={{ color: p.riskLevel === "high" ? "var(--err)" : "var(--fg)" }}>
                  <td>{p.date}</td><td>{p.age}</td><td>{p.hba1c ?? "—"}</td><td>{p.egfr ?? "—"}</td><td>{p.ascvd ?? "—"}</td><td>{p.riskLevel}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <div style={{ color: "var(--fg-3)", fontSize: 11, marginTop: 6 }}>Synthea 합성 종단(비PHI) · 시점별 ASCVD/CKD-EPI/종합지수 투영</div>
        </div>
      )}
    </main>
  );
}
