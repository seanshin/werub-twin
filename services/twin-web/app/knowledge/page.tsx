"use client";

import { useCallback, useEffect, useState } from "react";

const api = (p: string) => `/api/twin${p}`;

export default function KnowledgePage() {
  const [q, setQ] = useState("");
  const [res, setRes] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  // 조직 지식베이스(업로드 문서 RAG)
  const [docs, setDocs] = useState<any[]>([]);
  const [title, setTitle] = useState("");
  const [text, setText] = useState("");
  const [kbQ, setKbQ] = useState("");
  const [kbRes, setKbRes] = useState<any>(null);
  const [busy, setBusy] = useState(false);

  const loadDocs = useCallback(() => {
    fetch(api("/api/v1/knowledge/docs")).then((r) => r.json()).then((j) => setDocs(j?.data || [])).catch(() => {});
  }, []);
  useEffect(() => { loadDocs(); }, [loadDocs]);

  async function upload() {
    if (!title.trim() || !text.trim()) return;
    setBusy(true);
    try {
      await fetch(api("/api/v1/knowledge/docs"), { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ title, text }) });
      setTitle(""); setText(""); loadDocs();
    } finally { setBusy(false); }
  }
  async function kbAsk() {
    if (!kbQ.trim()) return;
    setBusy(true); setKbRes(null);
    try {
      const r = await fetch(api("/api/v1/knowledge/docs/ask"), { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ question: kbQ }) }).then((x) => x.json());
      setKbRes(r?.data);
    } finally { setBusy(false); }
  }
  async function delDoc(id: string) {
    await fetch(api(`/api/v1/knowledge/docs/${id}`), { method: "DELETE" });
    loadDocs();
  }

  const examples = ["당뇨 환자 목표 HbA1c는?", "고혈압 1기 치료 기준", "SGLT2 억제제의 신장 보호 효과", "협심증 환자 생활 지도"];

  async function ask(question?: string) {
    const text = (question ?? q).trim();
    if (!text) return;
    setQ(text); setLoading(true); setRes(null);
    try {
      const r = await fetch(api("/api/v1/knowledge/ask"), {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: text }),
      }).then((x) => x.json());
      setRes(r?.data || r?.error);
    } finally { setLoading(false); }
  }

  const card: React.CSSProperties = { background: "var(--card)", borderRadius: 12, padding: 18, border: "1px solid var(--border)", marginBottom: 14 };

  return (
    <main style={{ maxWidth: 820, margin: "0 auto", padding: 24, fontFamily: "system-ui" }}>
      <h1>📚 임상 지식 질의 (의학 KB RAG)</h1>
      <p style={{ color: "var(--fg-2)", marginTop: -8 }}>
        의학 지식 기반 근거 답변 · 비PHI 질의 권장 · <a href="/" style={{ color: "var(--link)" }}>← 대시보드</a>
      </p>

      <div style={card}>
        <div style={{ display: "flex", gap: 8 }}>
          <input value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === "Enter" && ask()}
            placeholder="임상 질문을 입력하세요"
            style={{ flex: 1, padding: "10px 12px", borderRadius: 8, border: "1px solid var(--border-strong)", background: "var(--el)", color: "var(--fg)" }} />
          <button onClick={() => ask()} disabled={loading}
            style={{ padding: "10px 18px", borderRadius: 8, background: "var(--link)", color: "#fff", border: 0, cursor: "pointer" }}>
            {loading ? "질의 중…" : "질의"}
          </button>
        </div>
        <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginTop: 10 }}>
          {examples.map((e) => (
            <button key={e} onClick={() => ask(e)} style={{ padding: "4px 10px", borderRadius: 14, background: "var(--el)", color: "var(--fg-2)", border: 0, cursor: "pointer", fontSize: 12 }}>{e}</button>
          ))}
        </div>
      </div>

      {res && (
        <div style={card}>
          {res.answer ? (
            <>
              <pre style={{ whiteSpace: "pre-wrap", fontSize: 14, color: "var(--fg)", margin: 0 }}>{res.answer}</pre>
              {res.sources?.length > 0 && (
                <div style={{ color: "var(--fg-2)", fontSize: 12, marginTop: 8 }}>출처: {res.sources.length}건</div>
              )}
              <div style={{ color: "var(--fg-3)", fontSize: 11, marginTop: 8 }}>⚠️ {res.disclaimer}</div>
            </>
          ) : (
            <div style={{ color: "var(--risk-high)" }}>질의 실패: {res.message || JSON.stringify(res).slice(0, 160)}</div>
          )}
        </div>
      )}

      {/* 조직 지식베이스 — 업로드 문서 RAG (P5-6) */}
      <div style={card}>
        <h3 style={{ marginTop: 0 }}>🗂 조직 지식베이스 (업로드 문서 RAG)</h3>
        <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="문서 제목(예: 당뇨 진료지침 2026)"
          style={{ width: "100%", padding: "8px 10px", borderRadius: 8, border: "1px solid var(--border-strong)", background: "var(--el)", color: "var(--fg)", boxSizing: "border-box", marginBottom: 6 }} />
        <textarea value={text} onChange={(e) => setText(e.target.value)} placeholder="문서 본문(가이드라인/논문 텍스트)" rows={3}
          style={{ width: "100%", padding: "8px 10px", borderRadius: 8, border: "1px solid var(--border-strong)", background: "var(--el)", color: "var(--fg)", boxSizing: "border-box" }} />
        <button onClick={upload} disabled={busy} style={{ marginTop: 6, padding: "7px 14px", borderRadius: 8, background: "var(--link)", color: "#fff", border: 0, cursor: "pointer" }}>업로드·색인</button>
        {docs.length > 0 && (
          <div style={{ marginTop: 10, fontSize: 13 }}>
            <div style={{ color: "var(--fg-2)", marginBottom: 4 }}>색인 문서 {docs.length}</div>
            {docs.map((d) => (
              <div key={d.docId} style={{ display: "flex", gap: 8, alignItems: "center", padding: "3px 0" }}>
                <span style={{ flex: 1 }}>📄 {d.title} <span style={{ color: "var(--fg-3)" }}>({d.chars}자)</span></span>
                <button onClick={() => delDoc(d.docId)} style={{ padding: "2px 8px", borderRadius: 6, background: "var(--risk-high-bg)", color: "var(--err)", border: 0, cursor: "pointer", fontSize: 12 }}>삭제</button>
              </div>
            ))}
          </div>
        )}
        <div style={{ display: "flex", gap: 8, marginTop: 12 }}>
          <input value={kbQ} onChange={(e) => setKbQ(e.target.value)} onKeyDown={(e) => e.key === "Enter" && kbAsk()} placeholder="업로드 문서에서 검색"
            style={{ flex: 1, padding: "8px 10px", borderRadius: 8, border: "1px solid var(--border-strong)", background: "var(--el)", color: "var(--fg)" }} />
          <button onClick={kbAsk} disabled={busy} style={{ padding: "8px 16px", borderRadius: 8, background: "var(--el)", color: "var(--fg)", border: 0, cursor: "pointer" }}>근거 검색</button>
        </div>
        {kbRes && (
          <div style={{ marginTop: 10 }}>
            {kbRes.passages?.length > 0 ? kbRes.passages.map((p: any, i: number) => (
              <div key={i} style={{ background: "var(--el)", borderRadius: 8, padding: 10, marginBottom: 6, fontSize: 13 }}>
                <b style={{ color: "var(--fg-2)" }}>{p.title}</b> <span style={{ color: "var(--fg-3)" }}>score {p.score?.toFixed?.(2)}</span>
                <div style={{ color: "var(--fg)", marginTop: 4 }}>{p.text}</div>
              </div>
            )) : <div style={{ color: "var(--fg-2)", fontSize: 13 }}>매칭 근거 없음</div>}
            <div style={{ color: "var(--fg-3)", fontSize: 11 }}>{kbRes.note}</div>
          </div>
        )}
      </div>

      <div style={{ color: "var(--fg-3)", fontSize: 12 }}>
        ※ ①공유 의학 KB(grounded 답변) + ②조직 지식베이스(업로드 문서 근거 검색). 의료진 **개인별 격리**는 per-user 인증(SSO/개별 계정) 도입 후 — 현재는 공유 로그인이라 조직 단위.
      </div>
    </main>
  );
}
