"use client";

import { useCallback, useRef, useState } from "react";
import { Card, Button, StatusChip, ProvenanceBadge, EmptyState, levelFromRiskLevel, type RiskLevel } from "@/components/ui";

const api = (p: string) => `/api/twin${p}`;

const SCENARIOS = [
  { v: "hemorrhage", label: "출혈 (악화)" },
  { v: "fluid_resuscitation", label: "수액소생 (악화→회복)" },
  { v: "pneumonia", label: "폐렴악화 (감염성)" },
];
const PROFILES = [
  { v: "adult_male", label: "성인 남성" },
  { v: "adult_female", label: "성인 여성" },
];
const SEVERITIES = [0.3, 0.5, 0.7, 0.8];
const HORIZONS = [300, 600, 900];

type Status = "idle" | "running" | "done" | "error" | "forbidden" | "disabled";

interface News2Pt { t_s: number; news2: number | null; band: string | null }
interface Result { scenario?: string; news2Trajectory?: News2Pt[]; trajectory?: any[]; disclaimer?: string }

/** NEWS2 예측 궤적 SVG — 0~max 스케일, 임계선(5 중·7 고), 마지막 밴드 색. */
function News2Chart({ pts }: { pts: News2Pt[] }) {
  const xs = pts.filter((p) => p.news2 != null);
  if (xs.length < 2) return null;
  const W = 560, H = 130, pad = 10;
  const vals = xs.map((p) => p.news2 as number);
  const max = Math.max(8, ...vals);
  const dx = (W - pad * 2) / (xs.length - 1);
  const x = (i: number) => pad + i * dx;
  const y = (v: number) => H - pad - (v / max) * (H - pad * 2);
  const line = xs.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p.news2 as number).toFixed(1)}`).join(" ");
  const lastLvl = levelFromRiskLevel(xs[xs.length - 1].band);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%" height={H} data-level={lastLvl} role="img" aria-label="NEWS2 예측 궤적">
      {[5, 7].map((t) => t < max && (
        <line key={t} x1={pad} x2={W - pad} y1={y(t)} y2={y(t)} stroke="var(--border)" strokeDasharray="3 3" />
      ))}
      <path d={`${line} L${x(xs.length - 1)},${H - pad} L${pad},${H - pad} Z`} fill="var(--lvl-bg)" />
      <path d={line} fill="none" stroke="var(--lvl)" strokeWidth={2} strokeLinecap="round" />
      {xs.map((p, i) => (
        <circle key={i} cx={x(i)} cy={y(p.news2 as number)} r={i === xs.length - 1 ? 4 : 2.5} fill="var(--lvl)" />
      ))}
    </svg>
  );
}

/** Pulse 예후 What-if(SOUP-18·관리자) — 시나리오 → 비동기 잡 → NEWS2 예측 곡선.
 *  전형환자 기전 What-if · 조언적 · 진단 아님. flag off면 503·비관리자면 403 graceful. */
export default function PulseForecastPanel() {
  const [scenario, setScenario] = useState("hemorrhage");
  const [profile, setProfile] = useState("adult_male");
  const [severity, setSeverity] = useState(0.7);
  const [horizon, setHorizon] = useState(600);
  const [status, setStatus] = useState<Status>("idle");
  const [res, setRes] = useState<Result | null>(null);
  const [err, setErr] = useState<string>("");
  const pollRef = useRef<number | null>(null);

  const stop = () => { if (pollRef.current) { window.clearTimeout(pollRef.current); pollRef.current = null; } };

  const run = useCallback(async () => {
    stop();
    setRes(null); setErr(""); setStatus("running");
    let r: Response;
    try {
      r = await fetch(api("/api/v1/kpi/pulse-forecast"), {
        method: "POST",
        body: JSON.stringify({ scenario, severity, profile, horizon_s: horizon, sample_s: 60 }),
      });
    } catch { setStatus("error"); setErr("요청 실패"); return; }
    if (r.status === 403) { setStatus("forbidden"); return; }
    if (r.status === 503) { setStatus("disabled"); return; }
    if (r.status !== 202) { setStatus("error"); setErr(`HTTP ${r.status}`); return; }
    const j = await r.json().catch(() => null);
    const jobId = j?.data?.jobId;
    if (!jobId) { setStatus("error"); setErr("잡 생성 실패"); return; }

    let tries = 0;
    const poll = async () => {
      tries += 1;
      const p = await fetch(api(`/api/v1/kpi/pulse-forecast/${jobId}`)).then((x) => x.json()).catch(() => null);
      const st = p?.data?.status;
      if (st === "done") { setRes(p.data.result || {}); setStatus("done"); return; }
      if (st === "failed") { setStatus("error"); setErr(p?.data?.error || "시뮬 실패"); return; }
      if (tries > 60) { setStatus("error"); setErr("시간 초과"); return; }
      pollRef.current = window.setTimeout(poll, 2000);
    };
    poll();
  }, [scenario, severity, profile, horizon]);

  const news2 = res?.news2Trajectory || [];
  const first = news2[0], last = news2[news2.length - 1];
  const lastLvl: RiskLevel = last ? levelFromRiskLevel(last.band) : "none";

  const sel: React.CSSProperties = { font: "var(--t-body)", padding: "6px 10px", borderRadius: 8,
    border: "1px solid var(--border)", background: "var(--card)", color: "var(--fg)" };

  return (
    <Card title="Pulse 예후 What-if" tier="derived" right={<ProvenanceBadge tier="derived" />}
      disclaimer="기전 생리 시뮬(Pulse) · 전형환자 What-if · 환자별 정밀 아님 · 조언적 · 진단 아님">
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center", marginBottom: 14 }}>
        <select aria-label="시나리오" value={scenario} onChange={(e) => setScenario(e.target.value)} style={sel}>
          {SCENARIOS.map((s) => <option key={s.v} value={s.v}>{s.label}</option>)}
        </select>
        <select aria-label="환자 프로필" value={profile} onChange={(e) => setProfile(e.target.value)} style={sel}>
          {PROFILES.map((s) => <option key={s.v} value={s.v}>{s.label}</option>)}
        </select>
        <select aria-label="중증도" value={severity} onChange={(e) => setSeverity(Number(e.target.value))} style={sel}>
          {SEVERITIES.map((s) => <option key={s} value={s}>중증도 {s}</option>)}
        </select>
        <select aria-label="예측 구간" value={horizon} onChange={(e) => setHorizon(Number(e.target.value))} style={sel}>
          {HORIZONS.map((s) => <option key={s} value={s}>{s / 60}분</option>)}
        </select>
        <Button variant="primary" busy={status === "running"} onClick={run}>예측 실행</Button>
      </div>

      {status === "idle" && <EmptyState kind="empty" desc="시나리오를 골라 예측을 실행하세요." />}
      {status === "running" && <EmptyState kind="empty" desc="기전 시뮬 실행 중… (비동기, 수십 초 소요)" />}
      {status === "forbidden" && <EmptyState kind="error" desc="관리자 전용 기능입니다." />}
      {status === "disabled" && <EmptyState kind="error" desc="Pulse 엔진이 비활성 상태입니다(PULSE_ENABLED)." />}
      {status === "error" && <EmptyState kind="error" desc={`오류: ${err}`} />}

      {status === "done" && (
        <div style={{ display: "grid", gap: 12 }}>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
            <StatusChip icon="🩺" label="NEWS2 시작" value={first?.news2 ?? "—"} level={first ? levelFromRiskLevel(first.band) : "none"} />
            <span style={{ color: "var(--fg-3)" }}>→</span>
            <StatusChip icon="⏱" label={`NEWS2 ${horizon / 60}분 후`} value={last?.news2 ?? "—"} level={lastLvl} showLevelTag />
            {last?.band && <span style={{ font: "var(--t-cap)", color: "var(--fg-2)" }}>예측 밴드: {last.band}</span>}
          </div>
          <News2Chart pts={news2} />
          <p style={{ font: "var(--t-cap)", color: "var(--fg-3)", margin: 0 }}>{res?.disclaimer}</p>
        </div>
      )}
    </Card>
  );
}
