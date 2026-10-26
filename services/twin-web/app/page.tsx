"use client";

import { useCallback, useEffect, useRef, useState } from "react";

// 동일 출처 프록시 (서버가 키 주입)
const api = (p: string) => `/api/twin${p}`;

type Twin = { twin_id: string; name: string; current_state: Record<string, any> };

const RISK_COLOR: Record<string, string> = { high: "var(--risk-high)", medium: "var(--risk-med)", low: "var(--risk-low)" };
const BED_COLOR: Record<string, string> = {
  OCCUPIED: "var(--risk-high)", AVAILABLE: "var(--risk-low)", CLEANING: "var(--risk-med)", BLOCKED: "var(--fg-3)",
};

export default function Dashboard() {
  const [deps, setDeps] = useState<Record<string, boolean> | null>(null);
  const [beds, setBeds] = useState<Twin[]>([]);
  const [devices, setDevices] = useState<Twin[]>([]);
  const [occ, setOcc] = useState<any>(null);
  const [comp, setComp] = useState<any>(null);
  const [riskDist, setRiskDist] = useState<any>(null);
  const [patientBoard, setPatientBoard] = useState<any>(null);
  const [cohort, setCohort] = useState<any>(null);   // A3 집단(병동 계층) 트윈
  const [alerts, setAlerts] = useState<any>(null);
  const [ops, setOps] = useState<{ icu?: any; er?: any; or?: any }>({});
  const [worklist, setWorklist] = useState<any[]>([]);
  const [me, setMe] = useState<any>(null);
  const [sess, setSess] = useState<any>(null);
  const [fresh, setFresh] = useState<any>(null);
  const [sim, setSim] = useState<any>(null);
  const [running, setRunning] = useState(false);
  const [erSweep, setErSweep] = useState<any>(null);
  const [sweeping, setSweeping] = useState(false);
  const [bedSweep, setBedSweep] = useState<any>(null);
  const [bedSweeping, setBedSweeping] = useState(false);
  const [forecast, setForecast] = useState<any>(null);
  const [heatmap, setHeatmap] = useState<any>(null);
  const [briefing, setBriefing] = useState<any>(null); // X5 운영 브리핑
  const [briefOpen, setBriefOpen] = useState(false);
  const [live, setLive] = useState(false); // X3: SSE 연결 상태 (실시간●/폴링○)
  const [cmpType, setCmpType] = useState("or_capacity"); // X6 시나리오 A/B 비교
  const [cmpA, setCmpA] = useState("");
  const [cmpB, setCmpB] = useState("");
  const [cmpRes, setCmpRes] = useState<any>(null);
  const [cmpBusy, setCmpBusy] = useState(false);

  const j = (p: string) => fetch(api(p)).then((r) => r.json()).catch(() => null);

  const refresh = useCallback(async () => {
    const [d, o, c, rd, b, dev, pb, al] = await Promise.all([
      j("/health/deps"),
      j("/api/v1/kpi/ops?metric=bed_occupancy"),
      j("/api/v1/kpi/devices?metric=inspection_compliance"),
      j("/api/v1/kpi/devices?metric=risk_distribution"),
      j("/api/v1/twins?type=facility&size=200"),
      j("/api/v1/twins?type=device&size=200"),
      j("/api/v1/kpi/patients?metric=risk_board"),
      j("/api/v1/alerts"),
    ]);
    j("/api/v1/kpi/forecast?metric=bed_occupancy&horizon=24").then((f) => setForecast(f?.data ?? null));
    j("/api/v1/kpi/patients?metric=risk_heatmap").then((h) => setHeatmap(h?.data ?? null));
    j("/api/v1/kpi/cohort").then((c2) => setCohort(c2?.data ?? null));
    j("/api/v1/briefing?window=24h").then((b) => setBriefing(b?.data ?? null));
    Promise.all([
      j("/api/v1/kpi/ops?metric=icu_occupancy"),
      j("/api/v1/kpi/ops?metric=er_wait"),
      j("/api/v1/kpi/ops?metric=or_utilization"),
    ]).then(([icu, er, or]) => setOps({ icu: icu?.data, er: er?.data, or: or?.data }));
    j("/api/v1/patients/worklist").then((w) => setWorklist(w?.data || []));
    j("/api/v1/me").then((m) => setMe(m?.data || null));
    fetch("/api/session").then((r) => (r.ok ? r.json() : null)).then((s) => setSess(s?.data || null)).catch(() => {});
    if (d) { setDeps(d.data); setFresh(d.meta?.ingest); }
    if (o) setOcc(o.data);
    if (c) setComp(c.data);
    if (rd) setRiskDist(rd.data);
    if (b) setBeds(b.data || []);
    if (dev) setDevices(dev.data || []);
    if (pb) setPatientBoard(pb.data);
    if (al) setAlerts(al);
  }, []);

  // X3: SSE 변경 푸시(연결 시 폴링 60s로 완화) — 끊기면 기존 15s 폴링 폴백 + 60s 후 재연결
  const liveRef = useRef(false);
  useEffect(() => {
    refresh();
    let es: EventSource | null = null;
    let retry: ReturnType<typeof setTimeout> | null = null;
    const connect = () => {
      try {
        es = new EventSource(api("/api/v1/stream/dashboard"));
        es.addEventListener("update", () => refresh());
        es.addEventListener("snapshot", () => { liveRef.current = true; setLive(true); });
        es.addEventListener("end", () => { es?.close(); liveRef.current = false; setLive(false); connect(); });
        es.onerror = () => {
          es?.close(); es = null;
          liveRef.current = false; setLive(false);
          retry = setTimeout(connect, 60000); // 60s 후 재연결 1회씩
        };
      } catch { liveRef.current = false; setLive(false); }
    };
    connect();
    const t = setInterval(() => { if (!liveRef.current) refresh(); }, 15000); // 폴백 폴링
    const slow = setInterval(() => { if (liveRef.current) refresh(); }, 60000); // 연결 중 보정 폴링
    return () => { clearInterval(t); clearInterval(slow); es?.close(); if (retry) clearTimeout(retry); };
  }, [refresh]);

  async function runSim() {
    setRunning(true); setSim(null);
    try {
      const created = await fetch(api("/api/v1/simulations"), {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ scenario_type: "bed_capacity", params: { add_beds: 20 } }),
      }).then((r) => r.json());
      const id = created.data.job_id;
      for (let i = 0; i < 30; i++) {
        await new Promise((r) => setTimeout(r, 1000));
        const job = await j(`/api/v1/simulations/${id}`);
        if (job?.data?.status === "done" || job?.data?.status === "failed") { setSim(job.data); break; }
      }
    } finally { setRunning(false); }
  }

  async function alertAction(key: string, action: "ack" | "resolve") {
    await fetch(api(`/api/v1/alerts/${key}/${action}`), { method: "POST" });
    const al = await j("/api/v1/alerts");
    if (al) setAlerts(al);
  }

  async function runSweep() {
    setSweeping(true); setErSweep(null);
    try {
      const r = await j("/api/v1/simulations/er-staffing/sweep?min_servers=2&max_servers=8&sla_p95=60");
      setErSweep(r?.data);
    } finally { setSweeping(false); }
  }

  async function runScenarioCompare() {
    // X6: 두 파라미터 시나리오를 잡으로 실행 → /scenarios/compare 델타
    setCmpBusy(true); setCmpRes(null);
    const runJob = async (params: any) => {
      const created = await fetch(api("/api/v1/simulations"), {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ scenario_type: cmpType, params }),
      }).then((r) => r.json());
      const id = created?.data?.job_id;
      for (let i = 0; i < 20 && id; i++) {
        await new Promise((r) => setTimeout(r, 1000));
        const job = await j(`/api/v1/simulations/${id}`);
        if (job?.data?.status === "done" || job?.data?.status === "failed") return id;
      }
      return id;
    };
    try {
      const pa = JSON.parse(cmpA || "{}"), pb = JSON.parse(cmpB || "{}");
      const [ia, ib] = await Promise.all([runJob(pa), runJob(pb)]);
      const r = await j(`/api/v1/scenarios/compare?a=${ia}&b=${ib}`);
      setCmpRes(r?.data || r?.error || { error: "비교 실패" });
    } catch (e: any) {
      setCmpRes({ error: "파라미터 JSON 오류: " + e.message });
    } finally { setCmpBusy(false); }
  }

  async function runBedSweep() {
    setBedSweeping(true); setBedSweep(null);
    try {
      const r = await j("/api/v1/simulations/bed-capacity/sweep?min_beds=10&max_beds=60&step=10&sla_wait_h=4");
      setBedSweep(r?.data);
    } finally { setBedSweeping(false); }
  }

  const card: React.CSSProperties = { background: "var(--card)", borderRadius: 12, padding: 18, border: "1px solid var(--border)" };
  const grid = (n: number): React.CSSProperties => ({ display: "grid", gridTemplateColumns: `repeat(${n}, 1fr)`, gap: 12 });

  // 병동별 그룹
  const byWard: Record<string, Twin[]> = {};
  for (const b of beds) { const w = b.current_state?.ward || "기타"; (byWard[w] ||= []).push(b); }

  return (
    <div className="tw-light" style={{ minHeight: "100vh" }}><main style={{ maxWidth: 1100, margin: "0 auto", padding: 24 }}>
      <h1>🏥 메디컬 디지털 트윈 — 운영 대시보드
        {me?.role && <span style={{ marginLeft: 10, fontSize: 13, padding: "3px 10px", borderRadius: 12, background: me.role === "admin" ? "var(--risk-med-bg)" : me.role === "nurse" ? "var(--risk-low-bg)" : "var(--el)", color: "var(--fg)", verticalAlign: "middle" }}>{me.role === "doctor" ? "의사" : me.role === "nurse" ? "간호" : me.role === "admin" ? "관리자" : me.role} · {me.uid}</span>}
        {sess?.expiresInSec != null && (
          <span style={{ marginLeft: 8, fontSize: 12, verticalAlign: "middle", color: "var(--fg-2)" }}>
            세션 {sess.expiresInSec < 600 ? <b style={{ color: "var(--warn)" }}>{Math.max(0, Math.round(sess.expiresInSec / 60))}분</b> : `${Math.round(sess.expiresInSec / 3600 * 10) / 10}시간`} 남음
            <button onClick={async () => { await fetch("/api/refresh", { method: "POST" }); const s = await fetch("/api/session").then((r) => (r.ok ? r.json() : null)); setSess(s?.data || null); }}
              style={{ marginLeft: 6, padding: "2px 8px", borderRadius: 6, border: 0, background: "var(--border-strong)", color: "var(--fg)", cursor: "pointer", fontSize: 11 }}>연장</button>
            <button onClick={() => fetch("/api/logout", { method: "POST" }).then(() => { window.location.href = "/login"; })}
              style={{ marginLeft: 4, padding: "2px 8px", borderRadius: 6, border: 0, background: "var(--risk-high-bg)", color: "var(--err)", cursor: "pointer", fontSize: 11 }}>로그아웃</button>
          </span>
        )}
      </h1>
      <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap", margin: "6px 0 14px", padding: "12px 16px", borderRadius: 14, border: "1px solid var(--ai-bd)", background: "linear-gradient(180deg, var(--ai-bg), var(--card))" }}>
        <span style={{ fontWeight: 700 }}>✨ 새 의무기록형 UI</span>
        <span style={{ color: "var(--fg-2)", fontSize: 13 }}>POMR 차트 · 출처 시각언어 · 12탭</span>
        <span style={{ flex: 1 }} />
        <a href="/ops" style={{ padding: "8px 14px", borderRadius: 10, background: "linear-gradient(180deg,#2f6bff,#2457e6)", color: "#fff", textDecoration: "none", fontWeight: 600, fontSize: 13 }}>🩺 운영 콘솔 →</a>
        <a href="/manual" style={{ padding: "8px 14px", borderRadius: 10, border: "1px solid var(--border-strong)", color: "var(--fg)", textDecoration: "none", fontSize: 13 }}>📖 사용 매뉴얼 →</a>
        <a href="/ui" style={{ padding: "8px 14px", borderRadius: 10, border: "1px solid var(--border-strong)", color: "var(--fg)", textDecoration: "none", fontSize: 13 }}>🎨 디자인 시스템 →</a>
      </div>
      <p style={{ color: "var(--fg-2)", marginTop: -8 }}>
        병상(운영) · 의료기기(PdM) 실시간 트윈 ·{" "}
        <span title={live ? "SSE 실시간 푸시 연결됨" : "15초 폴링 (SSE 미연결)"}
          style={{ color: live ? "var(--risk-low)" : "var(--fg-2)" }}>{live ? "● 실시간" : "○ 폴링 15s"}</span>
        {fresh?.ageSeconds != null && <span style={{ marginLeft: 8, padding: "2px 8px", borderRadius: 10, fontSize: 12, background: fresh.ageSeconds < 120 && fresh.lastOk !== false ? "var(--risk-low-bg)" : "var(--risk-med-bg)", color: fresh.ageSeconds < 120 && fresh.lastOk !== false ? "var(--ok)" : "var(--warn)" }}>데이터 {fresh.ageSeconds < 90 ? `${fresh.ageSeconds}초` : `${Math.round(fresh.ageSeconds / 60)}분`} 전{fresh.lastOk === false ? " ⚠️실패" : ""}</span>}
        {" · "}
        <a href="/3d" style={{ color: "var(--link)" }}>🧊 3D 병원 뷰 →</a>
        {"  ·  "}
        <a href="/organ" style={{ color: "var(--link)" }}>🫀 생체 트윈(PoC) →</a>
        {"  ·  "}
        <a href="/imaging" style={{ color: "var(--link)" }}>🩻 영상 AI 판독 →</a>
        {"  ·  "}
        <a href="/knowledge" style={{ color: "var(--link)" }}>📚 임상 지식 질의 →</a>
        {"  ·  "}
        <a href="/persona" style={{ color: "var(--link)" }}>🎭 페르소나 환자 →</a>
        {"  ·  "}
        <a href="/synthea" style={{ color: "var(--link)" }}>📈 종단 위험 궤적 →</a>
        {me?.role === "admin" && (<>{"  ·  "}<a href="/audit" style={{ color: "var(--warn)" }}>🛡 감사 대시보드 →</a>{"  ·  "}<a href="/alert-rules" style={{ color: "var(--warn)" }}>🔔 알림 라우팅 →</a></>)}
      </p>

      {/* X5: 오늘의 운영 브리핑 (접이식, 비PHI 집계) */}
      {briefing?.occupancy && (
        <div style={{ ...card, marginBottom: 16, cursor: "pointer" }} onClick={() => setBriefOpen(!briefOpen)}>
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <b>📋 오늘의 운영 브리핑</b>
            <span style={{ color: "var(--fg-2)", fontSize: 13 }}>
              병상 {briefing.occupancy.bedsNow != null ? `${Math.round(briefing.occupancy.bedsNow * 100)}%` : "—"} ·
              ER 대기 {briefing.occupancy.erWaitMin ?? "—"}분 ·
              미해소 알림 {briefing.alerts?.activeTotal ?? 0} ·
              고위험 {briefing.patients?.highRisk ?? 0}{briefing.patients?.deteriorating ? ` (악화 ${briefing.patients.deteriorating})` : ""}
            </span>
            <span style={{ marginLeft: "auto", color: "var(--link)" }}>{briefOpen ? "▲" : "▼"}</span>
          </div>
          {briefOpen && (
            <div style={{ marginTop: 10, fontSize: 13, color: "var(--fg)", display: "grid", gap: 4 }}>
              <div>• 병상 {briefing.occupancy.bedsOccupied}/{briefing.occupancy.bedsTotal} · ICU {briefing.occupancy.icuNow}/{briefing.occupancy.icuTotal} · OR {briefing.occupancy.orActive}/{briefing.occupancy.orRooms}</div>
              <div>• 알림: 기간 신규 {briefing.alerts?.newInWindow ?? 0}건 {briefing.alerts?.byType && Object.keys(briefing.alerts.byType).length > 0 ? `(${Object.entries(briefing.alerts.byType).map(([k, v]) => `${k} ${v}`).join(", ")})` : ""}</div>
              {briefing.forecast?.bedSaturationEta && <div style={{ color: "var(--warn)" }}>• ⚠️ 병상 포화 예상: {new Date(briefing.forecast.bedSaturationEta).toLocaleString("ko-KR", { month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit" })}</div>}
              <div style={{ color: "var(--fg-2)", fontSize: 12 }}>비PHI 운영 집계 · <a href="/api/twin/api/v1/briefing/export?format=md" style={{ color: "var(--link)" }}>MD</a> · <a href="/api/twin/api/v1/briefing/export?format=csv" style={{ color: "var(--link)" }}>CSV</a></div>
            </div>
          )}
        </div>
      )}

      {/* 알림 배너 (라이프사이클: ack/해소) */}
      {alerts?.meta?.count > 0 && (
        <div style={{ background: "var(--risk-high-bg)", border: "1px solid var(--risk-high-bg)", borderRadius: 12, padding: 14, marginBottom: 16 }}>
          <b style={{ color: "var(--err)" }}>🔔 활성 알림 {alerts.meta.count}건 (high {alerts.meta.high}{alerts.meta.acked ? ` · 확인 ${alerts.meta.acked}` : ""})</b>
          <div style={{ margin: "8px 0 0", display: "grid", gap: 4 }}>
            {alerts.data.slice(0, 8).map((a: any) => (
              <div key={a.key} style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13 }}>
                <span style={{ color: a.severity === "high" ? "var(--err)" : "var(--warn)", flex: 1 }}>
                  {a.status === "acked" && <span style={{ color: "var(--risk-low)" }}>✓ </span>}{a.message}
                  {a.ackedBy && <span style={{ color: "var(--fg-2)" }}> ({a.ackedBy})</span>}
                </span>
                {a.status !== "acked" && <button onClick={() => alertAction(a.key, "ack")} style={{ padding: "2px 8px", borderRadius: 6, background: "#2563eb", color: "#fff", border: 0, cursor: "pointer", fontSize: 11 }}>확인</button>}
                <button onClick={() => alertAction(a.key, "resolve")} style={{ padding: "2px 8px", borderRadius: 6, background: "var(--border-strong)", color: "var(--fg)", border: 0, cursor: "pointer", fontSize: 11 }}>해소</button>
              </div>
            ))}
            {alerts.data.length > 8 && <div style={{ color: "var(--fg-2)", fontSize: 12 }}>… 외 {alerts.data.length - 8}건</div>}
          </div>
        </div>
      )}

      {/* 워크리스트 (E3: 위험×알림 정렬) */}
      {worklist.length > 0 && (
        <div style={{ background: "var(--card)", borderRadius: 12, padding: 16, border: "1px solid var(--border)", marginBottom: 16 }}>
          <h3 style={{ marginTop: 0 }}>🩺 워크리스트 — 우선순위 환자 ({worklist.length})</h3>
          <div style={{ display: "grid", gap: 4 }}>
            {worklist.slice(0, 8).map((w: any) => (
              <a key={w.twinId} href={`/patient/${(w.patientRef || "").replace("Patient/", "")}/chart`}
                style={{ display: "flex", alignItems: "center", gap: 10, padding: "5px 8px", background: "var(--el)", borderRadius: 8, fontSize: 13, color: "var(--fg)", textDecoration: "none" }}>
                <span style={{ width: 8, height: 8, borderRadius: 4, background: RISK_COLOR[w.riskLevel] || "var(--fg-3)" }} />
                <span style={{ flex: 1, color: "var(--link)" }}>{w.patientRef} ↗</span>
                {w.bedRef && <span style={{ color: "var(--fg-2)", fontSize: 12 }}>{w.bedRef.replace("bed-", "").slice(-4)}</span>}
                {w.alertHigh > 0 && <span style={{ color: "var(--err)", fontSize: 12 }}>🔔{w.alertHigh}</span>}
                {w.deteriorating && <span title={`악화 추세 ${w.slopePerDay}/일`} style={{ color: "var(--err)", fontSize: 12, background: "var(--risk-high-bg)", padding: "1px 6px", borderRadius: 8 }}>↗ 악화</span>}
                <span style={{ fontSize: 12, color: RISK_COLOR[w.riskLevel] }}>{w.riskLevel} {w.riskScore}</span>
              </a>
            ))}
          </div>
        </div>
      )}

      {/* 연동 상태 */}
      <div style={{ ...card, marginBottom: 16 }}>
        <div style={{ display: "flex", gap: 18, flexWrap: "wrap", alignItems: "center" }}>
          <b style={{ color: "var(--fg-2)" }}>연동</b>
          {deps ? Object.entries(deps).map(([k, v]) => (
            <span key={k}>{v ? "🟢" : "🔴"} {k}</span>
          )) : "로딩…"}
        </div>
      </div>

      {/* KPI 카드 */}
      <div style={{ ...grid(3), marginBottom: 16 }}>
        <div style={card}>
          <div style={{ color: "var(--fg-2)" }}>병상 점유율</div>
          <div style={{ fontSize: 34 }}>{occ ? `${(occ.value * 100).toFixed(1)}%` : "—"}</div>
          <div style={{ color: "var(--fg-2)", fontSize: 13 }}>{occ ? `${occ.occupied}/${occ.total} 병상` : ""}</div>
        </div>
        <div style={card}>
          <div style={{ color: "var(--fg-2)" }}>기기 점검 준수율</div>
          <div style={{ fontSize: 34 }}>{comp ? `${(comp.compliance_rate * 100).toFixed(1)}%` : "—"}</div>
          <div style={{ color: "var(--fg-2)", fontSize: 13 }}>{comp ? `기한초과 ${comp.overdue}/${comp.total}` : ""}</div>
        </div>
        <div style={card}>
          <div style={{ color: "var(--fg-2)" }}>기기 위험분포</div>
          <div style={{ fontSize: 22, marginTop: 6 }}>
            {riskDist ? (
              <span>
                <span style={{ color: RISK_COLOR.high }}>● {riskDist.distribution.high} high</span>{"  "}
                <span style={{ color: RISK_COLOR.medium }}>● {riskDist.distribution.medium}</span>{"  "}
                <span style={{ color: RISK_COLOR.low }}>● {riskDist.distribution.low}</span>
              </span>
            ) : "—"}
          </div>
        </div>
      </div>

      {/* X1: 병상 점유 24h 예측 (운영지표 한정 — 임상 판단 아님) */}
      {forecast?.points?.length > 0 && (() => {
        const pts = forecast.points as { ts: string; value: number; lo: number; hi: number }[];
        const W = 640, H = 90, n = pts.length;
        const x = (i: number) => (i / (n - 1)) * W;
        const y = (v: number) => H - Math.max(0, Math.min(1, v)) * H;
        const line = pts.map((p, i) => `${x(i)},${y(p.value)}`).join(" ");
        const band = [...pts.map((p, i) => `${x(i)},${y(p.hi)}`),
                      ...[...pts].reverse().map((p, i) => `${x(n - 1 - i)},${y(p.lo)}`)].join(" ");
        const m = forecast.model || {};
        return (
          <div style={{ ...card, marginBottom: 16 }}>
            <h3 style={{ marginTop: 0 }}>
              📈 병상 점유 예측 (24h)
              {forecast.saturationEta && (
                <span style={{ marginLeft: 10, fontSize: 13, padding: "2px 10px", borderRadius: 10, background: "var(--risk-med-bg)", color: "var(--warn)" }}>
                  ⚠️ 포화({">"}90%) 예상 {new Date(forecast.saturationEta).toLocaleString("ko-KR", { month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit" })}
                </span>
              )}
            </h3>
            <svg viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", height: 90, display: "block" }}>
              <line x1={0} y1={y(0.9)} x2={W} y2={y(0.9)} stroke="var(--risk-high-bg)" strokeDasharray="4 4" />
              <polygon points={band} fill="#2563eb22" />
              <polyline points={line} fill="none" stroke="var(--link)" strokeWidth={2} strokeDasharray="5 3" />
            </svg>
            <div style={{ color: "var(--fg-2)", fontSize: 12, marginTop: 6 }}>
              {m.insufficientHistory
                ? <span style={{ color: "var(--warn)" }}>⚠️ 학습 데이터 축적 중({m.trainDays ?? 0}일) — 단순 이동평균 예측, 신뢰 제한적</span>
                : <>모델 {m.name} · 학습 {m.trainDays}일{forecast.mape != null && <> · 백테스트 MAPE {forecast.mape}%</>}{m.shortHistory && <span style={{ color: "var(--warn)" }}> · 학습구간 14일 미만</span>}</>}
              {" · "}점선=예측 · 밴드=95% CI · 적색선=포화 임계 · <b>운영지표 한정(임상 판단 아님)</b>
            </div>
          </div>
        );
      })()}

      {/* ICU / ER / OR (운영 확장) */}
      <div style={{ ...grid(3), marginBottom: 16 }}>
        <div style={card}>
          <div style={{ color: "var(--fg-2)" }}>ICU 점유율</div>
          <div style={{ fontSize: 30 }}>{ops.icu?.value != null ? `${(ops.icu.value * 100).toFixed(0)}%` : "—"}</div>
          <div style={{ color: "var(--fg-2)", fontSize: 13 }}>{ops.icu ? `${ops.icu.occupied ?? "?"}/${ops.icu.total ?? "?"} 병상` : ""}</div>
        </div>
        <div style={card}>
          <div style={{ color: "var(--fg-2)" }}>ER 평균 대기</div>
          <div style={{ fontSize: 30 }}>{ops.er?.value != null ? `${ops.er.value}분` : "—"}</div>
          <div style={{ color: "var(--fg-2)", fontSize: 13 }}>응급실</div>
        </div>
        <div style={card}>
          <div style={{ color: "var(--fg-2)" }}>OR 가동률</div>
          <div style={{ fontSize: 30 }}>{ops.or?.value != null ? `${(ops.or.value * 100).toFixed(0)}%` : "—"}</div>
          <div style={{ color: "var(--fg-2)", fontSize: 13 }}>{ops.or ? `가동 ${ops.or.active ?? "?"}/${ops.or.rooms ?? "?"} · 예정 ${ops.or.scheduled ?? 0}` : ""}</div>
        </div>
      </div>

      {/* 병상 맵 */}
      <div style={{ ...card, marginBottom: 16 }}>
        <h3 style={{ marginTop: 0 }}>병상 맵 ({beds.length})</h3>
        {Object.entries(byWard).map(([w, list]) => (
          <div key={w} style={{ marginBottom: 12 }}>
            <div style={{ color: "var(--fg-2)", fontSize: 13, marginBottom: 6 }}>병동 {w} — {list.length}</div>
            <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
              {list.map((b) => (
                <div key={b.twin_id} title={`${b.name} / ${b.current_state?.status}`}
                  style={{ width: 34, height: 34, borderRadius: 6, background: BED_COLOR[b.current_state?.status] || "var(--border-strong)",
                    display: "flex", alignItems: "center", justifyContent: "center", fontSize: 10 }}>
                  {b.current_state?.bed || "•"}
                </div>
              ))}
            </div>
          </div>
        ))}
        <div style={{ color: "var(--fg-2)", fontSize: 12, marginTop: 6 }}>
          🟥 사용 · 🟩 가용 · 🟧 청소중 · ⬜ 차단
        </div>
      </div>

      {/* 기기 PdM */}
      <div style={{ ...card, marginBottom: 16 }}>
        <h3 style={{ marginTop: 0 }}>의료기기 예지보전 ({devices.length})</h3>
        <div style={{ display: "grid", gap: 6 }}>
          {devices
            .sort((a, b) => (b.current_state?.riskScore || 0) - (a.current_state?.riskScore || 0))
            .map((d) => {
              const s = d.current_state || {};
              return (
                <div key={d.twin_id} style={{ display: "flex", alignItems: "center", gap: 10, padding: "6px 10px", background: "var(--el)", borderRadius: 8 }}>
                  <span style={{ width: 10, height: 10, borderRadius: 5, background: RISK_COLOR[s.riskLevel] || "var(--fg-3)" }} />
                  <span style={{ flex: 1 }}>{d.name}</span>
                  <span style={{ color: "var(--fg-2)", fontSize: 12 }}>{s.category || ""}</span>
                  {s.usageSessions > 0 && (
                    <span style={{ fontSize: 12, color: "var(--fg-3)" }}
                      title={`누적 ${s.usageHours ?? "—"}h · ${s.usagePatientCount ?? "—"}명 · ${s.usageSessions}세션`}>
                      🔧 {s.usageHours}h{s.usageIntensity != null ? ` · 강도 ${Math.round(s.usageIntensity * 100)}%` : ""}
                    </span>
                  )}
                  <span style={{ fontSize: 12 }}>risk {s.riskScore}</span>
                  {s.overdueInspection && <span style={{ color: RISK_COLOR.high, fontSize: 12 }}>점검초과</span>}
                </div>
              );
            })}
        </div>
      </div>

      {/* 집단(병동 계층) 트윈 — A3 population health (비PHI 집계) */}
      {cohort && cohort.total > 0 && (
        <div style={{ ...card, marginBottom: 16 }}>
          <h3 style={{ marginTop: 0 }}>
            집단 트윈 — 병동 위험분포 ({cohort.total}명)
            <span style={{ fontSize: 13, color: "var(--fg-2)" }}>
              {"  "}· 평균 위험 {cohort.meanRiskScore ?? "—"} · 악화 {cohort.deteriorating}
            </span>
          </h3>
          <div style={{ fontSize: 13, marginBottom: 8 }}>
            <span style={{ color: RISK_COLOR.high }}>● {cohort.high} high</span>{"  "}
            <span style={{ color: RISK_COLOR.medium }}>● {cohort.medium}</span>{"  "}
            <span style={{ color: RISK_COLOR.low }}>● {cohort.low}</span>
            {cohort.burden && <span style={{ color: "var(--fg-2)", marginLeft: 10 }}>부담: 질환 {cohort.burden.cond ?? "—"} · 약물 {cohort.burden.meds ?? "—"}</span>}
          </div>
          <div style={{ display: "grid", gap: 4 }}>
            {(cohort.byWard || []).map((w: any) => (
              <div key={w.ward} style={{ display: "flex", alignItems: "center", gap: 10, padding: "5px 10px", background: "var(--el)", borderRadius: 8, fontSize: 12 }}>
                <span style={{ flex: 1, fontWeight: 600 }}>{w.ward}</span>
                <span style={{ color: "var(--fg-2)" }}>{w.total}명</span>
                <span style={{ color: RISK_COLOR.high }}>high {w.high}</span>
                <span style={{ color: RISK_COLOR.medium }}>med {w.medium}</span>
                <span style={{ color: RISK_COLOR.low }}>low {w.low}</span>
                <span>평균 {w.meanRiskScore ?? "—"}</span>
                {w.deteriorating > 0 && <span style={{ color: RISK_COLOR.high }}>↑악화 {w.deteriorating}</span>}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* 환자 위험 보드 (Phase 3, 비PHI 파생지표) */}
      <div style={{ ...card, marginBottom: 16 }}>
        <h3 style={{ marginTop: 0 }}>
          고위험 환자 보드 ({patientBoard?.total ?? 0})
          {patientBoard ? <span style={{ color: RISK_COLOR.high, fontSize: 14 }}>  · high {patientBoard.high}</span> : null}
        </h3>
        <div style={{ display: "grid", gap: 6 }}>
          {(patientBoard?.board || []).map((p: any) => (
            <div key={p.patientRef} style={{ display: "flex", alignItems: "center", gap: 10, padding: "6px 10px", background: "var(--el)", borderRadius: 8 }}>
              <span style={{ width: 10, height: 10, borderRadius: 5, background: RISK_COLOR[p.riskLevel] || "var(--fg-3)" }} />
              <a href={`/patient/${(p.patientRef || "").replace("Patient/", "")}/chart`} style={{ flex: 1, fontSize: 13, color: "var(--link)", textDecoration: "none" }}>{p.patientRef} ↗</a>
              {p.bedRef && <span style={{ color: "var(--fg-2)", fontSize: 12 }}>{p.bedRef}</span>}
              <span style={{ fontSize: 12 }}>재입원 {p.readmissionRisk ?? "—"} · 합병증 {p.complicationRisk ?? "—"}</span>
              <span style={{ fontSize: 12, color: RISK_COLOR[p.riskLevel] }}>{p.riskLevel} {p.riskScore}</span>
              <span style={{ fontSize: 11, color: p.aiStatus === "ok" ? "var(--risk-low)" : "var(--risk-med)" }}>{p.aiStatus}</span>
            </div>
          ))}
        </div>
        <div style={{ color: "var(--fg-2)", fontSize: 12, marginTop: 6 }}>
          ⚠️ AI 참고용 예측 (임상 판단 대체 아님) · PHI는 트윈 미저장(상세는 HIS 온디맨드)
        </div>
      </div>

      {/* X2: 병동 위험 히트맵 (24h × 4h 버킷, 비PHI 집계) */}
      {heatmap?.wards?.length > 0 && (
        <div style={{ ...card, marginBottom: 16 }}>
          <h3 style={{ marginTop: 0 }}>🗺 병동 위험 히트맵 (24h · 평균 riskScore)</h3>
          <table style={{ borderCollapse: "collapse", fontSize: 12 }}>
            <thead><tr>
              <th style={{ textAlign: "left", color: "var(--fg-2)", paddingRight: 10 }}>병동</th>
              {(heatmap.buckets || []).map((b: string) => (
                <th key={b} style={{ color: "var(--fg-2)", fontWeight: 400, padding: "0 4px" }}>
                  {new Date(b).toLocaleTimeString("ko-KR", { hour: "2-digit" })}
                </th>
              ))}
            </tr></thead>
            <tbody>
              {heatmap.wards.map((w: any) => (
                <tr key={w.ward}>
                  <td style={{ paddingRight: 10 }}>{w.ward}</td>
                  {w.values.map((v: number | null, i: number) => (
                    <td key={i} title={v != null ? `${v}` : "데이터 없음"}
                      style={{ width: 56, height: 26, textAlign: "center", borderRadius: 4,
                        background: v == null ? "var(--el)" : v >= 0.6 ? "var(--risk-high-bg)" : v >= 0.4 ? "var(--risk-med-bg)" : "var(--risk-low-bg)",
                        color: v == null ? "var(--fg-3)" : "var(--fg)" }}>
                      {v != null ? v.toFixed(2) : "·"}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
          <div style={{ color: "var(--fg-2)", fontSize: 12, marginTop: 6 }}>🟩 &lt;0.4 · 🟧 0.4~0.6 · 🟥 ≥0.6 — 환자 식별자 없는 병동 단위 집계</div>
        </div>
      )}

      {/* What-if (RBAC: 간호 역할 숨김 — 운영/의사결정 도구) */}
      {me?.role !== "nurse" && (<>
      <div style={card}>
        <h3 style={{ marginTop: 0 }}>What-if 예측: 병상 +20 증설</h3>
        <button onClick={runSim} disabled={running}
          style={{ padding: "8px 16px", borderRadius: 8, background: "#2563eb", color: "#fff", border: 0, cursor: "pointer" }}>
          {running ? "시뮬레이션 중…" : "실행 (HIS 실데이터 캘리브레이션)"}
        </button>
        {sim?.result?.delta && (
          <div style={{ marginTop: 12, display: "flex", gap: 18, flexWrap: "wrap" }}>
            {Object.entries(sim.result.delta).map(([k, v]: any) => (
              <span key={k}><b>{k}</b>: {v > 0 ? "+" : ""}{v}</span>
            ))}
          </div>
        )}
      </div>

      {/* ER 인력 최적화 */}
      <div style={{ ...card, marginTop: 16 }}>
        <h3 style={{ marginTop: 0 }}>ER 인력 최적화 (SLA p95 ≤ 60분)</h3>
        <button onClick={runSweep} disabled={sweeping}
          style={{ padding: "8px 16px", borderRadius: 8, background: "#2563eb", color: "#fff", border: 0, cursor: "pointer" }}>
          {sweeping ? "분석 중…" : "인력 시나리오 분석 (HIS 실데이터)"}
        </button>
        {erSweep && (
          <div style={{ marginTop: 12 }}>
            {erSweep.recommended && (
              <div style={{ marginBottom: 10, color: "var(--risk-low)" }}>
                ✅ 권장 인력 <b style={{ fontSize: 20 }}>{erSweep.recommended.servers}명</b>
                <span style={{ color: "var(--fg-2)", fontSize: 13 }}> (p95 {erSweep.recommended.p95_wait_min}분 · 평균 {erSweep.recommended.avg_wait_min}분)</span>
              </div>
            )}
            <table style={{ width: "100%", fontSize: 13, borderCollapse: "collapse" }}>
              <thead><tr style={{ color: "var(--fg-2)", textAlign: "left" }}>
                <th>인력</th><th>평균 대기</th><th>p95 대기</th><th>처리</th>
              </tr></thead>
              <tbody>
                {erSweep.results.map((r: any) => {
                  const ok = r.er_p95_wait_min <= 60;
                  const rec = erSweep.recommended?.servers === r.servers;
                  return (
                    <tr key={r.servers} style={{ background: rec ? "var(--risk-low-bg)" : "transparent", color: ok ? "var(--fg)" : "var(--err)" }}>
                      <td>{r.servers}명{rec ? " ★" : ""}</td><td>{r.er_avg_wait_min}분</td><td>{r.er_p95_wait_min}분</td><td>{r.er_seen}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
            <div style={{ color: "var(--fg-2)", fontSize: 12, marginTop: 6 }}>
              캘리브레이션: 도착 {erSweep.calibration?.er_arrival_per_hour ?? "—"}/h · 서비스 {erSweep.calibration?.er_service_min_mean ?? "—"}분
            </div>
          </div>
        )}
      </div>

      {/* 병상 증설 최적화 */}
      <div style={{ ...card, marginTop: 16 }}>
        <h3 style={{ marginTop: 0 }}>병상 증설 최적화 (입원대기 SLA ≤ 4h)</h3>
        <button onClick={runBedSweep} disabled={bedSweeping}
          style={{ padding: "8px 16px", borderRadius: 8, background: "#2563eb", color: "#fff", border: 0, cursor: "pointer" }}>
          {bedSweeping ? "분석 중…" : "병상 시나리오 분석 (HIS 실데이터)"}
        </button>
        {bedSweep && (
          <div style={{ marginTop: 12 }}>
            {bedSweep.recommended && (
              <div style={{ marginBottom: 10, color: "var(--risk-low)" }}>
                ✅ 권장 병상 <b style={{ fontSize: 20 }}>{bedSweep.recommended.num_beds}개</b>
                <span style={{ color: "var(--fg-2)", fontSize: 13 }}> (대기 {bedSweep.recommended.avg_wait_h}h · 점유 {(bedSweep.recommended.occupancy * 100).toFixed(0)}%)</span>
              </div>
            )}
            <table style={{ width: "100%", fontSize: 13, borderCollapse: "collapse" }}>
              <thead><tr style={{ color: "var(--fg-2)", textAlign: "left" }}>
                <th>병상</th><th>점유율</th><th>입원 대기</th><th>회전율</th>
              </tr></thead>
              <tbody>
                {bedSweep.results.map((r: any) => {
                  const rec = bedSweep.recommended?.num_beds === r.num_beds;
                  return (
                    <tr key={r.num_beds} style={{ background: rec ? "var(--risk-low-bg)" : "transparent" }}>
                      <td>{r.num_beds}개{rec ? " ★" : ""}</td><td>{(r.avg_bed_occupancy * 100).toFixed(0)}%</td>
                      <td>{r.avg_admission_wait_hours}h</td><td>{r.bed_turnover_per_day}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
            <div style={{ color: "var(--fg-2)", fontSize: 12, marginTop: 6 }}>
              캘리브레이션: 도착 {bedSweep.calibration?.arrival_per_hour ?? "—"}/h · 재원 {bedSweep.calibration?.los_hours_mean ?? "—"}h
            </div>
          </div>
        )}
      </div>

      {/* X6: 시나리오 A/B 비교 */}
      <div style={{ ...card, marginTop: 16 }}>
        <h3 style={{ marginTop: 0 }}>🔬 시나리오 A/B 비교 (X6)</h3>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center", marginBottom: 8 }}>
          <select value={cmpType} onChange={(e) => setCmpType(e.target.value)}
            style={{ background: "var(--el)", border: "1px solid var(--border-strong)", borderRadius: 6, color: "var(--fg)", padding: "6px 8px", fontSize: 13 }}>
            <option value="or_capacity">OR 가동률</option>
            <option value="er_surge">ER 서지</option>
            <option value="ward_transfer">병동 전동</option>
            <option value="maint_schedule">유지보수 일정</option>
          </select>
          <input value={cmpA} onChange={(e) => setCmpA(e.target.value)} placeholder='A 파라미터 JSON (예: {"or_rooms":4})'
            style={{ flex: 1, minWidth: 200, background: "var(--el)", border: "1px solid var(--border-strong)", borderRadius: 6, color: "var(--fg)", padding: "6px 8px", fontSize: 13 }} />
          <input value={cmpB} onChange={(e) => setCmpB(e.target.value)} placeholder='B 파라미터 JSON (예: {"or_rooms":6})'
            style={{ flex: 1, minWidth: 200, background: "var(--el)", border: "1px solid var(--border-strong)", borderRadius: 6, color: "var(--fg)", padding: "6px 8px", fontSize: 13 }} />
          <button onClick={runScenarioCompare} disabled={cmpBusy}
            style={{ padding: "8px 16px", borderRadius: 8, background: "#2563eb", color: "#fff", border: 0, cursor: "pointer" }}>
            {cmpBusy ? "비교 중…" : "A/B 실행·비교"}</button>
        </div>
        {cmpRes && (cmpRes.error
          ? <div style={{ color: "var(--err)", fontSize: 13 }}>{cmpRes.error?.message || cmpRes.error}</div>
          : (
            <table style={{ width: "100%", fontSize: 13, borderCollapse: "collapse" }}>
              <thead><tr style={{ color: "var(--fg-2)", textAlign: "left" }}><th>KPI</th><th>A</th><th>B</th><th>Δ(B−A)</th></tr></thead>
              <tbody>
                {Object.keys(cmpRes.delta || {}).map((k) => (
                  <tr key={k} style={{ borderBottom: "1px solid var(--el)" }}>
                    <td style={{ padding: "4px 0" }}>{k}</td><td>{cmpRes.a?.[k]}</td><td>{cmpRes.b?.[k]}</td>
                    <td style={{ color: cmpRes.delta[k] > 0 ? "var(--ok)" : cmpRes.delta[k] < 0 ? "var(--err)" : "var(--fg-2)" }}>
                      {cmpRes.delta[k] > 0 ? "+" : ""}{cmpRes.delta[k]}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ))}
        <div style={{ color: "var(--fg-2)", fontSize: 12, marginTop: 6 }}>동일 시나리오 타입의 두 파라미터를 실행해 KPI 델타 비교(시드 고정 시 재현). 결과는 시드·임의성에 따라 변동.</div>
      </div>
      </>)}
    </main></div>
  );
}
