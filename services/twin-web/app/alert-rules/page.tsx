"use client";

import { useCallback, useEffect, useState } from "react";

const api = (p: string) => `/api/twin${p}`;
const card: React.CSSProperties = { background: "var(--card)", borderRadius: 12, padding: 18, border: "1px solid var(--border)", marginBottom: 16 };
const input: React.CSSProperties = { background: "var(--el)", border: "1px solid var(--border-strong)", borderRadius: 6, color: "var(--fg)", padding: "5px 8px", fontSize: 13 };
const btn = (bg: string): React.CSSProperties => ({ ...input, background: bg, border: 0, cursor: "pointer" });

export default function AlertRulesPage() {
  const [me, setMe] = useState<any>(null);
  const [rules, setRules] = useState<any[]>([]);
  const [channels, setChannels] = useState<any[]>([]);
  const [dispatches, setDispatches] = useState<any[]>([]);
  const [err, setErr] = useState("");
  // 신규 규칙 폼
  const [name, setName] = useState("");
  const [matchType, setMatchType] = useState("*");
  const [matchSev, setMatchSev] = useState("*");
  const [chans, setChans] = useState("");
  const [escMin, setEscMin] = useState("");
  // 신규 채널 폼
  const [chName, setChName] = useState("");
  const [chTarget, setChTarget] = useState("");

  const load = useCallback(async () => {
    setErr("");
    const r = await fetch(api("/api/v1/alert-rules"));
    if (r.status === 403) { setErr("관리자 전용 — 접근 권한이 없습니다."); return; }
    setRules((await r.json())?.data || []);
    setChannels((await fetch(api("/api/v1/alert-channels")).then((x) => x.json()).catch(() => null))?.data || []);
    setDispatches((await fetch(api("/api/v1/alert-rules/dispatches?limit=50")).then((x) => x.json()).catch(() => null))?.data || []);
  }, []);

  useEffect(() => {
    fetch(api("/api/v1/me")).then((r) => r.json()).then((j) => setMe(j?.data || null)).catch(() => {});
    load();
  }, [load]);

  async function createRule() {
    if (!name.trim()) return;
    await fetch(api("/api/v1/alert-rules"), { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, match_type: matchType || "*", match_severity: matchSev || "*",
        channels: chans.split(",").map((c) => c.trim()).filter(Boolean),
        escalate_after_min: escMin ? Number(escMin) : null,
        escalate_channels: escMin ? chans.split(",").map((c) => c.trim()).filter(Boolean) : null }) });
    setName(""); setChans(""); setEscMin(""); load();
  }
  async function delRule(id: string) { await fetch(api(`/api/v1/alert-rules/${id}`), { method: "DELETE" }); load(); }
  async function upsertChannel() {
    if (!chName.trim() || !chTarget.trim()) return;
    await fetch(api("/api/v1/alert-channels"), { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name: chName, target: chTarget }) });
    setChName(""); setChTarget(""); load();
  }
  async function delChannel(n: string) { await fetch(api(`/api/v1/alert-channels/${n}`), { method: "DELETE" }); load(); }

  if (me && me.role !== "admin") {
    return (
      <main style={{ maxWidth: 720, margin: "0 auto", padding: 24, fontFamily: "system-ui", color: "var(--fg)" }}>
        <h1>🔒 알림 라우팅</h1>
        <div style={{ ...card, color: "var(--risk-med)" }}>관리자 전용 화면입니다. (현재 역할: {me.role})</div>
        <a href="/" style={{ color: "var(--link)" }}>← 대시보드</a>
      </main>
    );
  }

  return (
    <main style={{ maxWidth: 1000, margin: "0 auto", padding: 24, fontFamily: "system-ui", color: "var(--fg)" }}>
      <h1>🔔 알림 라우팅·에스컬레이션 (X4)</h1>
      <p style={{ color: "var(--fg-2)", marginTop: -8 }}>규칙·채널·발송 이력 관리 · 관리자 전용 · <a href="/" style={{ color: "var(--link)" }}>← 대시보드</a></p>
      {err && <div style={{ ...card, color: "var(--risk-high)" }}>{err}</div>}

      {/* 규칙 */}
      <div style={card}>
        <h3 style={{ marginTop: 0 }}>규칙 ({rules.length})</h3>
        <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center", marginBottom: 10 }}>
          <input style={input} placeholder="규칙명" value={name} onChange={(e) => setName(e.target.value)} />
          <input style={{ ...input, width: 120 }} placeholder="type glob(*)" value={matchType} onChange={(e) => setMatchType(e.target.value)} />
          <select style={input} value={matchSev} onChange={(e) => setMatchSev(e.target.value)}>
            <option value="*">전 severity</option><option value="high">high</option><option value="medium">medium</option>
          </select>
          <input style={{ ...input, width: 160 }} placeholder="채널(쉼표)" value={chans} onChange={(e) => setChans(e.target.value)} />
          <input style={{ ...input, width: 110 }} placeholder="에스컬레이션 분" value={escMin} onChange={(e) => setEscMin(e.target.value)} />
          <button onClick={createRule} style={btn("var(--link)")}>+ 규칙 추가</button>
        </div>
        <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
          <thead><tr style={{ color: "var(--fg-2)", textAlign: "left", borderBottom: "1px solid var(--border-strong)" }}>
            <th style={{ padding: "5px 8px" }}>규칙</th><th>type</th><th>sev</th><th>채널</th><th>에스컬</th><th></th></tr></thead>
          <tbody>
            {rules.map((r) => (
              <tr key={r.id} style={{ borderBottom: "1px solid var(--el)" }}>
                <td style={{ padding: "5px 8px" }}>{r.name}</td>
                <td style={{ color: "var(--ai)" }}>{r.matchType}</td><td>{r.matchSeverity}</td>
                <td>{(r.channels || []).join(", ") || "—"}</td>
                <td>{r.escalateAfterMin ? `${r.escalateAfterMin}분` : "—"}</td>
                <td><button onClick={() => delRule(r.id)} style={btn("var(--risk-high-bg)")}>삭제</button></td>
              </tr>
            ))}
            {!rules.length && <tr><td colSpan={6} style={{ padding: 12, color: "var(--fg-2)", textAlign: "center" }}>규칙 없음 — 0개면 기존 단일 webhook 폴백</td></tr>}
          </tbody>
        </table>
      </div>

      {/* 채널 */}
      <div style={card}>
        <h3 style={{ marginTop: 0 }}>채널 ({channels.length})</h3>
        <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginBottom: 10 }}>
          <input style={input} placeholder="채널명(예: slack)" value={chName} onChange={(e) => setChName(e.target.value)} />
          <input style={{ ...input, width: 220 }} placeholder=".env 참조키(TWIN_CH_SLACK)" value={chTarget} onChange={(e) => setChTarget(e.target.value)} />
          <button onClick={upsertChannel} style={btn("var(--link)")}>+ 채널</button>
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          {channels.map((c) => (
            <span key={c.name} style={{ ...input, display: "flex", gap: 6, alignItems: "center" }}>
              {c.enabled ? "🟢" : "⚪"} <b>{c.name}</b> <span style={{ color: "var(--fg-2)" }}>{c.target}</span>
              <button onClick={() => delChannel(c.name)} style={{ ...btn("var(--risk-high-bg)"), padding: "1px 6px" }}>×</button>
            </span>
          ))}
          {!channels.length && <span style={{ color: "var(--fg-2)", fontSize: 13 }}>채널 없음 — URL 비밀은 .env, DB엔 참조키만</span>}
        </div>
      </div>

      {/* 발송 이력 */}
      <div style={card}>
        <h3 style={{ marginTop: 0 }}>발송 이력 (최근 50)</h3>
        <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
          <thead><tr style={{ color: "var(--fg-2)", textAlign: "left", borderBottom: "1px solid var(--border-strong)" }}>
            <th style={{ padding: "5px 8px" }}>시각</th><th>유형</th><th>sev</th><th>규칙</th><th>채널</th><th>결과</th></tr></thead>
          <tbody>
            {dispatches.map((d, i) => (
              <tr key={i} style={{ borderBottom: "1px solid var(--el)" }}>
                <td style={{ padding: "5px 8px", whiteSpace: "nowrap" }}>{d.ts?.replace("T", " ").slice(0, 19)}</td>
                <td style={{ color: "var(--ai)" }}>{d.alertType}{d.escalated ? " ↑" : ""}</td>
                <td>{d.severity}</td><td>{d.ruleName || "—"}</td><td>{(d.channels || []).join(", ") || "—"}</td>
                <td style={{ color: d.result === "sent" ? "var(--ok)" : d.result === "failed" ? "var(--err)" : "var(--fg-2)" }}>{d.result}</td>
              </tr>
            ))}
            {!dispatches.length && <tr><td colSpan={6} style={{ padding: 12, color: "var(--fg-2)", textAlign: "center" }}>발송 이력 없음</td></tr>}
          </tbody>
        </table>
        <div style={{ color: "var(--fg-2)", fontSize: 12, marginTop: 6 }}>비PHI — 알림 키·유형만(채널 URL 미기록) · audit_anomaly는 관리자 채널 외 전송 시 blocked_channel</div>
      </div>
    </main>
  );
}
