"use client";

import { useCallback, useEffect, useState } from "react";
import { Card, EmptyState, Skeleton, ProvenanceBadge, Button } from "@/components/ui";

const api = (p: string) => `/api/twin${p}`;

type WbResult = { kind: "ok" | "consent" | "smart" | "error"; msg: string } | null;

function ResultBanner({ r }: { r: WbResult }) {
  if (!r) return null;
  const map = {
    ok: { c: "var(--ok)", bg: "var(--risk-low-bg)", bd: "var(--risk-low-bd)", ico: "✅" },
    consent: { c: "var(--warn)", bg: "var(--risk-med-bg)", bd: "var(--risk-med-bd)", ico: "🔒" },
    smart: { c: "var(--warn)", bg: "var(--risk-med-bg)", bd: "var(--risk-med-bd)", ico: "🔑" },
    error: { c: "var(--err)", bg: "var(--risk-high-bg)", bd: "var(--risk-high-bd)", ico: "⚠" },
  }[r.kind];
  return (
    <div role="status" style={{ marginTop: 8, padding: "8px 12px", borderRadius: 8, background: map.bg, border: `1px solid ${map.bd}`, color: map.c, font: "var(--t-cap)" }}>
      {map.ico} {r.msg}
    </div>
  );
}

export interface HandoffTabProps { patientId: string }

/** 탭⑪ 인계·기록전송 — SBAR + HIS writeback(AI-flag·동의·SMART, 3상태)(설계서 §4.11). */
export default function HandoffTab({ patientId }: HandoffTabProps) {
  const [sbar, setSbar] = useState<any>(null);
  const [state, setState] = useState<"loading" | "ok" | "error">("loading");
  const [riskWb, setRiskWb] = useState<WbResult>(null);
  const [sbarWb, setSbarWb] = useState<WbResult>(null);
  const [busy, setBusy] = useState<"risk" | "sbar" | null>(null);

  const load = useCallback(async () => {
    setState("loading");
    try {
      const r = await fetch(api(`/api/v1/patients/${patientId}/handoff`)).then((x) => x.json());
      if (!r?.data?.sbar) return setState("error");
      setSbar(r.data); setState("ok");
    } catch { setState("error"); }
  }, [patientId]);

  useEffect(() => { load(); }, [load]);

  const writeback = useCallback(async (kind: "risk" | "sbar") => {
    setBusy(kind);
    const set = kind === "risk" ? setRiskWb : setSbarWb;
    set(null);
    try {
      const r = await fetch(api(`/api/v1/patients/${patientId}/writeback/${kind}`), { method: "POST" }).then((x) => x.json());
      if (r?.data?.written) set({ kind: "ok", msg: `차트에 저장되었습니다(WeRU.B 표시·감사 기록)${r.data.id ? ` · ID ${r.data.id}` : ""}.` });
      else if (r?.data?.status === "consent_required") set({ kind: "consent", msg: "환자 동의가 확인되지 않아 저장할 수 없습니다." });
      else if (r?.error?.code === "SMART_SESSION_REQUIRED") set({ kind: "smart", msg: "SMART 세션 필요 — 차트에서 다시 진입(환자별 토큰)." });
      else set({ kind: "error", msg: r?.error?.message || "저장 실패" });
    } catch { set({ kind: "error", msg: "저장 실패" }); }
    finally { setBusy(null); }
  }, [patientId]);

  if (state === "loading") return <Card title="인계·기록전송"><Skeleton height={90} /></Card>;
  if (state === "error") return <Card title="인계·기록전송"><EmptyState kind="error" action={<Button onClick={load}>재시도</Button>} /></Card>;

  return (
    <div style={{ display: "grid", gap: 12 }}>
      <Card title="SBAR 인계" tier="derived" right={<ProvenanceBadge tier="derived" />}
        disclaimer={sbar?.disclaimer || "참고용 자동 요약 · 임상 판단 대체 아님"}>
        <div style={{ display: "grid", gap: 6 }}>
          {(["S", "B", "A", "R"] as const).map((k) => (
            <div key={k} style={{ display: "grid", gridTemplateColumns: "20px 1fr", gap: 8 }}>
              <span style={{ font: "var(--t-h2)", color: "var(--link)" }}>{k}</span>
              <span style={{ font: "var(--t-body)", color: "var(--fg)" }}>{sbar.sbar[k] || "—"}</span>
            </div>
          ))}
        </div>
        <p style={{ font: "var(--t-cap)", color: "var(--fg-3)", margin: "10px 0 0" }}>
          S 상황(Situation) · B 배경(Background) · A 평가(Assessment) · R 권고(Recommendation) — SBAR 표준 인계 형식
        </p>
      </Card>

      <Card title="HIS 차트 저장 (Write-back)" tier="derived">
        <p style={{ font: "var(--t-cap)", color: "var(--fg-3)", margin: "0 0 10px" }}>
          per-user SMART 토큰(환자 스코프·IDOR 차단) · WeRU.B 표시 필수 · 양측 감사 기록.
        </p>
        <div style={{ display: "grid", gap: 12, gridTemplateColumns: "1fr 1fr" }}>
          <div>
            <Button variant="primary" busy={busy === "risk"} onClick={() => writeback("risk")}>📤 RiskAssessment 저장</Button>
            <ResultBanner r={riskWb} />
          </div>
          <div>
            <Button variant="primary" busy={busy === "sbar"} onClick={() => writeback("sbar")}>📤 SBAR DocumentReference 저장</Button>
            <ResultBanner r={sbarWb} />
          </div>
        </div>
      </Card>
    </div>
  );
}
