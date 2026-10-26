"use client";

import { useCallback, useEffect, useState } from "react";

const api = (p: string) => `/api/twin${p}`;

type Row = {
  id: number; ts: string; actor_uid: string; actor_role: string;
  action: string; resource: string | null; endpoint: string | null; source_ip: string | null;
};

const card: React.CSSProperties = { background: "var(--card)", borderRadius: 12, padding: 18, border: "1px solid var(--border)", marginBottom: 16 };
const input: React.CSSProperties = { background: "var(--el)", border: "1px solid var(--border-strong)", borderRadius: 6, color: "var(--fg)", padding: "5px 8px", fontSize: 13 };

export default function AuditPage() {
  const [me, setMe] = useState<any>(null);
  const [rows, setRows] = useState<Row[]>([]);
  const [stats, setStats] = useState<any>(null);
  const [anomalies, setAnomalies] = useState<any[]>([]); // X9 감사 이상탐지
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string>("");
  // 필터
  const [actor, setActor] = useState("");
  const [resource, setResource] = useState("");
  const [endpoint, setEndpoint] = useState("");
  const [since, setSince] = useState("");
  const [until, setUntil] = useState("");
  const [offset, setOffset] = useState(0);
  const LIMIT = 100;
  // 규제 자문(의료법 RAG) — 거버넌스/IEC·SaMD 준비
  const [legalQ, setLegalQ] = useState("");
  const [legalA, setLegalA] = useState<any>(null);
  const [legalBusy, setLegalBusy] = useState(false);
  const askLegal = async () => {
    if (legalQ.trim().length < 4) return;
    setLegalBusy(true); setLegalA(null);
    try {
      const r = await fetch(api("/api/v1/audit/legal"), {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: legalQ }),
      }).then((x) => x.json());
      setLegalA(r?.data || { answer: r?.error?.message || "응답 없음" });
    } catch { setLegalA({ answer: "요청 실패" }); }
    setLegalBusy(false);
  };

  useEffect(() => {
    fetch(api("/api/v1/me")).then((r) => r.json()).then((j) => setMe(j?.data || null)).catch(() => {});
  }, []);

  const qs = useCallback(() => {
    const p = new URLSearchParams();
    if (actor) p.set("actor", actor);
    if (resource) p.set("resource", resource);
    if (endpoint) p.set("endpoint", endpoint);
    if (since) p.set("since", new Date(since).toISOString());
    if (until) p.set("until", new Date(until).toISOString());
    return p;
  }, [actor, resource, endpoint, since, until]);

  const load = useCallback(async (off = 0) => {
    setLoading(true); setErr("");
    try {
      const p = qs(); p.set("limit", String(LIMIT)); p.set("offset", String(off));
      const r = await fetch(api(`/api/v1/audit/logs?${p}`));
      if (r.status === 403) { setErr("관리자 전용 — 접근 권한이 없습니다."); setRows([]); return; }
      const j = await r.json();
      setRows(j?.data || []); setTotal(j?.meta?.total || 0); setOffset(off);
      const sp = qs();
      const s = await fetch(api(`/api/v1/audit/stats?${sp}`)).then((x) => x.json()).catch(() => null);
      setStats(s?.data || null);
      const an = await fetch(api("/api/v1/audit/anomalies")).then((x) => x.json()).catch(() => null);
      setAnomalies(an?.data || []);
    } finally { setLoading(false); }
  }, [qs]);

  useEffect(() => { load(0); /* eslint-disable-next-line */ }, []);

  const exportUrl = (fmt: string) => {
    const p = qs(); p.set("format", fmt);
    return api(`/api/v1/audit/export?${p}`);
  };

  if (me && me.role !== "admin") {
    return (
      <main style={{ maxWidth: 720, margin: "0 auto", padding: 24, fontFamily: "system-ui" }}>
        <h1>🔒 감사 대시보드</h1>
        <div style={{ ...card, color: "var(--risk-med)" }}>관리자 전용 화면입니다. (현재 역할: {me.role})</div>
        <a href="/" style={{ color: "var(--link)" }}>← 대시보드</a>
      </main>
    );
  }

  return (
    <main style={{ maxWidth: 1080, margin: "0 auto", padding: 24, fontFamily: "system-ui", color: "var(--fg)" }}>
      <h1>🛡 감사 대시보드 — PHI 접근 이력 (ATNA)</h1>
      <p style={{ color: "var(--fg-2)", marginTop: -8 }}>
        누가·언제·무엇에 접근했는지 추적 · 관리자 전용 · <a href="/" style={{ color: "var(--link)" }}>← 대시보드</a>
      </p>

      {err && <div style={{ ...card, color: "var(--risk-high)" }}>{err}</div>}

      {/* X9: 감사 이상탐지 (규칙기반 — burst·volume·offhours) */}
      <div style={{ ...card, border: anomalies.length ? "1px solid var(--risk-high-bg)" : "1px solid var(--border)",
        background: anomalies.length ? "var(--risk-high-bg)" : "var(--card)" }}>
        <h3 style={{ marginTop: 0 }}>
          🔍 감사 이상탐지 {anomalies.length > 0
            ? <span style={{ color: "var(--err)" }}>— {anomalies.length}건 탐지</span>
            : <span style={{ color: "var(--ok)", fontSize: 14 }}>— 이상 없음</span>}
        </h3>
        {anomalies.length > 0 ? (
          <div style={{ display: "grid", gap: 6 }}>
            {anomalies.map((a, i) => (
              <div key={i} style={{ display: "flex", alignItems: "center", gap: 10, fontSize: 13,
                padding: "5px 8px", background: "var(--el)", borderRadius: 8 }}>
                <span style={{ padding: "1px 8px", borderRadius: 8, fontSize: 12,
                  background: a.pattern === "burst" ? "var(--risk-high-bg)" : a.pattern === "volume" ? "var(--risk-med-bg)" : "var(--ai)",
                  color: "var(--warn)" }}>{a.pattern}</span>
                <span style={{ flex: 1 }}>actor <b>{a.actor}</b></span>
                <span style={{ color: "var(--err)" }}>{a.count}건 / {a.window}</span>
              </div>
            ))}
          </div>
        ) : <div style={{ color: "var(--fg-2)", fontSize: 13 }}>단시간 대량·심야 대량 PHI 접근 패턴 상시 감시 중(규칙기반, 비PHI 집계).</div>}
        <div style={{ color: "var(--fg-2)", fontSize: 12, marginTop: 6 }}>
          ⚠️ 이상은 자동 의심이 아니라 검토 신호 — actor·집계만(resource 본문 미포함). 알림은 관리자 채널 전용.
        </div>
      </div>

      {stats && (
        <div style={{ ...card, display: "flex", gap: 28, flexWrap: "wrap" }}>
          <span>총 접근 <b style={{ fontSize: 22 }}>{stats.total}</b></span>
          <span style={{ color: "var(--fg-2)" }}>상위 actor: {(stats.by_actor || []).slice(0, 3).map((a: any) => `${a.key}(${a.count})`).join(", ") || "—"}</span>
          <span style={{ color: "var(--fg-2)" }}>상위 endpoint: {(stats.by_endpoint || []).slice(0, 3).map((a: any) => `${a.key}(${a.count})`).join(", ") || "—"}</span>
        </div>
      )}

      <div style={card}>
        <h3 style={{ marginTop: 0 }}>⚖️ 규제 자문 — 의료법 RAG <span style={{ color: "var(--fg-3)", fontSize: 12 }}>(IEC 62304/SaMD · 동의·기록·개인정보 적법성)</span></h3>
        <div style={{ display: "flex", gap: 8 }}>
          <input style={{ ...input, flex: 1 }} placeholder="예: 디지털 트윈 비식별 데이터로 위험예측 시 동의 요건은?"
            value={legalQ} onChange={(e) => setLegalQ(e.target.value)} onKeyDown={(e) => e.key === "Enter" && askLegal()} />
          <button onClick={askLegal} disabled={legalBusy} style={{ padding: "6px 14px", borderRadius: 8, background: "var(--el)", color: "var(--fg)", border: 0, cursor: "pointer" }}>{legalBusy ? "질의 중…" : "질의"}</button>
        </div>
        {legalA && (
          <div style={{ marginTop: 10, padding: "10px 12px", background: "var(--el)", borderRadius: 8, fontSize: 13, color: "var(--fg)" }}>
            <div style={{ whiteSpace: "pre-wrap" }}>{legalA.answer}</div>
            {(typeof legalA.legalBasis === "string" ? legalA.legalBasis : (legalA.legalBasis || []).join(", ")) && (
              <div style={{ color: "var(--link)", fontSize: 12, marginTop: 6 }}>근거: {typeof legalA.legalBasis === "string" ? legalA.legalBasis : legalA.legalBasis.join(", ")}</div>
            )}
            {legalA.citations?.length > 0 && (
              <div style={{ color: "var(--fg-2)", fontSize: 12, marginTop: 4 }}>
                인용: {legalA.citations.slice(0, 4).map((c: any) => (typeof c === "string" ? c : c.law_name || c.title || c.authority)).filter(Boolean).join(" · ")}
              </div>
            )}
            {legalA.disclaimer && <div style={{ color: "var(--fg-3)", fontSize: 11, marginTop: 6 }}>⚠️ {legalA.disclaimer}</div>}
          </div>
        )}
      </div>

      <div style={{ ...card, display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
        <input style={input} placeholder="actor(uid)" value={actor} onChange={(e) => setActor(e.target.value)} />
        <input style={input} placeholder="resource 포함" value={resource} onChange={(e) => setResource(e.target.value)} />
        <input style={input} placeholder="endpoint" value={endpoint} onChange={(e) => setEndpoint(e.target.value)} />
        <label style={{ color: "var(--fg-2)", fontSize: 12 }}>부터 <input style={input} type="datetime-local" value={since} onChange={(e) => setSince(e.target.value)} /></label>
        <label style={{ color: "var(--fg-2)", fontSize: 12 }}>까지 <input style={input} type="datetime-local" value={until} onChange={(e) => setUntil(e.target.value)} /></label>
        <button onClick={() => load(0)} style={{ ...input, background: "var(--link)", border: 0, cursor: "pointer" }}>조회</button>
        <a href={exportUrl("csv")} download="twin-audit.csv" style={{ ...input, background: "var(--border-strong)", textDecoration: "none" }}>CSV</a>
        <a href={exportUrl("atna")} download="twin-audit.atna.xml" style={{ ...input, background: "var(--border-strong)", textDecoration: "none" }}>ATNA XML</a>
      </div>

      <div style={card}>
        <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 8 }}>
          <h3 style={{ margin: 0 }}>접근 로그 {loading && <span style={{ color: "var(--fg-2)", fontSize: 13 }}>…</span>}</h3>
          <span style={{ color: "var(--fg-2)", fontSize: 13 }}>총 {total}건 · {offset + 1}–{offset + rows.length}</span>
        </div>
        <div style={{ overflowX: "auto" }}>
          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
            <thead>
              <tr style={{ color: "var(--fg-2)", textAlign: "left", borderBottom: "1px solid var(--border-strong)" }}>
                <th style={{ padding: "6px 8px" }}>시각</th><th>actor</th><th>역할</th><th>action</th><th>resource</th><th>endpoint</th><th>IP</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id} style={{ borderBottom: "1px solid var(--el)" }}>
                  <td style={{ padding: "6px 8px", whiteSpace: "nowrap" }}>{r.ts?.replace("T", " ").slice(0, 19)}</td>
                  <td>{r.actor_uid}</td>
                  <td>{r.actor_role}</td>
                  <td style={{ color: "var(--ai)" }}>{r.action}</td>
                  <td style={{ color: "var(--link)" }}>{r.resource || "—"}</td>
                  <td>{r.endpoint || "—"}</td>
                  <td style={{ color: "var(--fg-2)" }}>{r.source_ip || "—"}</td>
                </tr>
              ))}
              {!rows.length && !loading && (
                <tr><td colSpan={7} style={{ padding: 16, color: "var(--fg-2)", textAlign: "center" }}>기록 없음</td></tr>
              )}
            </tbody>
          </table>
        </div>
        <div style={{ display: "flex", gap: 8, marginTop: 10 }}>
          <button disabled={offset === 0} onClick={() => load(Math.max(0, offset - LIMIT))}
            style={{ ...input, cursor: offset === 0 ? "default" : "pointer", opacity: offset === 0 ? 0.5 : 1 }}>← 이전</button>
          <button disabled={offset + rows.length >= total} onClick={() => load(offset + LIMIT)}
            style={{ ...input, cursor: offset + rows.length >= total ? "default" : "pointer", opacity: offset + rows.length >= total ? 0.5 : 1 }}>다음 →</button>
        </div>
      </div>

      <div style={{ color: "var(--fg-2)", fontSize: 12 }}>
        ⚠️ 감사 로그는 접근 사실(누가·언제·무엇)만 기록 — 임상 페이로드 미저장. ATNA(RFC 3881) 내보내기로 SIEM/감사저장소 연동.
      </div>
    </main>
  );
}
