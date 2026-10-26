"use client";

import { useEffect, useRef, useState } from "react";

const api = (p: string) => `/api/twin${p}`;

export default function PersonaPage() {
  const [personas, setPersonas] = useState<any[]>([]);
  const [persona, setPersona] = useState("anxious");
  const [scenario, setScenario] = useState("흉통으로 내원한 외래 초진");
  const [history, setHistory] = useState<{ role: string; content: string }[]>([]);
  const [msg, setMsg] = useState("");
  const [loading, setLoading] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    fetch(api("/api/v1/persona/list")).then((r) => r.json()).then((j) => setPersonas(j?.data || [])).catch(() => {});
  }, []);
  useEffect(() => { endRef.current?.scrollIntoView({ behavior: "smooth" }); }, [history, loading]);

  async function send() {
    const text = msg.trim(); if (!text || loading) return;
    const newHist = [...history, { role: "user", content: text }];
    setHistory(newHist); setMsg(""); setLoading(true);
    try {
      const r = await fetch(api("/api/v1/persona/chat"), {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ persona, scenario, history, message: text }),
      }).then((x) => x.json());
      const reply = r?.data?.reply || r?.error?.message || "(응답 없음)";
      setHistory([...newHist, { role: "assistant", content: reply }]);
    } finally { setLoading(false); }
  }
  function reset() { setHistory([]); }

  const card: React.CSSProperties = { background: "var(--card)", borderRadius: 12, padding: 16, border: "1px solid var(--border)", marginBottom: 14 };

  return (
    <main style={{ maxWidth: 760, margin: "0 auto", padding: 24, fontFamily: "system-ui" }}>
      <h1>🎭 페르소나 가상 환자 (교육·문진 훈련)</h1>
      <p style={{ color: "var(--fg-2)", marginTop: -8 }}>
        합성 가상환자 롤플레이 · 실제 환자/PHI 아님 · <a href="/" style={{ color: "var(--link)" }}>← 대시보드</a>
      </p>

      <div style={card}>
        <div style={{ display: "flex", gap: 10, flexWrap: "wrap", alignItems: "center" }}>
          <select value={persona} onChange={(e) => { setPersona(e.target.value); reset(); }}
            style={{ padding: "8px 10px", borderRadius: 8, background: "var(--el)", color: "var(--fg)", border: "1px solid var(--border-strong)" }}>
            {personas.map((p) => <option key={p.id} value={p.id}>{p.id} — {p.trait}</option>)}
          </select>
          <input value={scenario} onChange={(e) => setScenario(e.target.value)} placeholder="시나리오"
            style={{ flex: 1, minWidth: 200, padding: "8px 10px", borderRadius: 8, background: "var(--el)", color: "var(--fg)", border: "1px solid var(--border-strong)" }} />
          <button onClick={reset} style={{ padding: "8px 12px", borderRadius: 8, background: "var(--border-strong)", color: "#fff", border: 0, cursor: "pointer" }}>대화 초기화</button>
        </div>
      </div>

      <div style={{ ...card, minHeight: 320, display: "flex", flexDirection: "column" }}>
        <div style={{ flex: 1 }}>
          {history.length === 0 && <div style={{ color: "var(--fg-3)", fontSize: 13 }}>가상 환자에게 문진을 시작하세요 (예: "어디가 불편하세요?")</div>}
          {history.map((h, i) => (
            <div key={i} style={{ display: "flex", justifyContent: h.role === "user" ? "flex-end" : "flex-start", margin: "6px 0" }}>
              <span style={{ maxWidth: "75%", padding: "8px 12px", borderRadius: 12, fontSize: 14,
                background: h.role === "user" ? "var(--link)" : "var(--el)", color: "var(--fg)" }}>
                {h.role === "assistant" && "🧑‍🦱 "}{h.content}
              </span>
            </div>
          ))}
          {loading && <div style={{ color: "var(--fg-2)", fontSize: 13 }}>환자가 답하는 중…</div>}
          <div ref={endRef} />
        </div>
        <div style={{ display: "flex", gap: 8, marginTop: 10 }}>
          <input value={msg} onChange={(e) => setMsg(e.target.value)} onKeyDown={(e) => e.key === "Enter" && send()}
            placeholder="의료진 질문" style={{ flex: 1, padding: "10px 12px", borderRadius: 8, background: "var(--el)", color: "var(--fg)", border: "1px solid var(--border-strong)" }} />
          <button onClick={send} disabled={loading} style={{ padding: "10px 18px", borderRadius: 8, background: "var(--link)", color: "#fff", border: 0, cursor: "pointer" }}>전송</button>
        </div>
      </div>
      <div style={{ color: "var(--fg-3)", fontSize: 12 }}>⚠️ 교육용 합성 환자 — 실제 진료/PHI 아님.</div>
    </main>
  );
}
