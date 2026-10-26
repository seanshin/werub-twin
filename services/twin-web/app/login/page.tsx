"use client";

import { useState } from "react";

export default function LoginPage() {
  const [pw, setPw] = useState("");
  const [err, setErr] = useState("");
  const [loading, setLoading] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true); setErr("");
    try {
      const r = await fetch("/api/login", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ password: pw }),
      });
      if (r.ok) {
        const next = new URLSearchParams(window.location.search).get("next") || "/";
        window.location.href = next.startsWith("/") ? next : "/";
      } else {
        const j = await r.json().catch(() => ({}));
        setErr(j?.error?.message || "로그인 실패");
      }
    } finally { setLoading(false); }
  }

  return (
    <main style={{ minHeight: "100vh", display: "grid", placeItems: "center", fontFamily: "system-ui", background: "var(--bg)", color: "var(--fg)" }}>
      <form onSubmit={submit} style={{ background: "var(--card)", padding: 28, borderRadius: 14, border: "1px solid var(--border)", width: 320 }}>
        <h2 style={{ marginTop: 0 }}>🏥 메디컬 디지털 트윈</h2>
        <p style={{ color: "var(--fg-2)", fontSize: 13, marginTop: -6 }}>접근하려면 로그인하세요.</p>
        <input type="password" value={pw} onChange={(e) => setPw(e.target.value)} autoFocus placeholder="비밀번호"
          style={{ width: "100%", padding: "10px 12px", borderRadius: 8, border: "1px solid var(--border-strong)", background: "var(--el)", color: "var(--fg)", boxSizing: "border-box" }} />
        {err && <div style={{ color: "var(--err)", fontSize: 13, marginTop: 8 }}>{err}</div>}
        <button type="submit" disabled={loading}
          style={{ width: "100%", marginTop: 12, padding: "10px", borderRadius: 8, background: "#2563eb", color: "#fff", border: 0, cursor: "pointer" }}>
          {loading ? "확인 중…" : "로그인"}
        </button>
        <p style={{ color: "var(--fg-3)", fontSize: 11, marginTop: 12 }}>PHI 접근 통제 · 세션 8시간</p>
      </form>
    </main>
  );
}
