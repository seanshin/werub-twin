"use client";

import { useCallback, useEffect, useState } from "react";
import { Card, EmptyState, Skeleton, ProvenanceBadge, Button } from "@/components/ui";

const api = (p: string) => `/api/twin${p}`;

const METRIC_KEY: Record<string, string> = {
  "K-CVD": "kcvdAscvd10yrPct", PREVENT: "preventAscvd10yrPct", PCE: "ascvd10yrPct",
};

function List({ items, color }: { items?: string[]; color: string }) {
  if (!items?.length) return null;
  return (
    <ul style={{ margin: "4px 0 0", paddingLeft: 18, display: "grid", gap: 3 }}>
      {items.map((c, i) => <li key={i} style={{ font: "var(--t-body)", color }}>{c}</li>)}
    </ul>
  );
}

function Slider({ label, value, min, max, step, unit, onChange }: {
  label: string; value: number; min: number; max: number; step: number; unit: string; onChange: (v: number) => void;
}) {
  return (
    <label style={{ display: "grid", gap: 4 }}>
      <span style={{ font: "var(--t-cap)", color: "var(--fg-2)", display: "flex", justifyContent: "space-between" }}>
        <span>{label}</span><span className="tnum" style={{ color: "var(--fg)" }}>{value}{unit}</span>
      </span>
      <input type="range" min={min} max={max} step={step} value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        style={{ accentColor: "var(--link)", width: "100%" }} />
    </label>
  );
}

export interface CdsTabProps { patientId: string; base: any | null }

/** 탭⑩ 의사결정지원 — 서사(AI)·SBAR·What-if(설계서 §4.10). 비식별·면책 일관. */
export default function CdsTab({ patientId, base }: CdsTabProps) {
  const [narr, setNarr] = useState<any>(null);
  const [nState, setNState] = useState<"loading" | "ok" | "error">("loading");
  const [sbar, setSbar] = useState<any>(null);

  // What-if 상태
  const [hba1c, setHba1c] = useState<number>(base?.inputs?.hba1c ?? 7);
  const [ldl, setLdl] = useState<number>(base?.inputs?.ldl ?? 140);
  const [smoker, setSmoker] = useState<boolean>(!!base?.inputs?.smoker);
  const [wf, setWf] = useState<any>(null);
  const [wfBusy, setWfBusy] = useState(false);

  const loadNarr = useCallback(async () => {
    setNState("loading");
    try {
      const r = await fetch(api(`/api/v1/patients/${patientId}/narrative?evidence=true`)).then((x) => x.json());
      if (!r?.data) return setNState("error");
      setNarr(r.data); setNState("ok");
    } catch { setNState("error"); }
  }, [patientId]);

  const loadSbar = useCallback(async () => {
    try {
      const r = await fetch(api(`/api/v1/patients/${patientId}/handoff?evidence=true`)).then((x) => x.json());
      setSbar(r?.data || null);
    } catch { /* noop */ }
  }, [patientId]);

  useEffect(() => { loadNarr(); loadSbar(); }, [loadNarr, loadSbar]);

  // What-if: 슬라이더 변경 → 디바운스 fetch
  useEffect(() => {
    const t = setTimeout(async () => {
      setWfBusy(true);
      try {
        const q = `hba1c=${hba1c}&ldl=${ldl}&smoker=${smoker}`;
        const r = await fetch(api(`/api/v1/patients/${patientId}/risk-projection?${q}`)).then((x) => x.json());
        setWf(r?.data?.whatif || null);
      } catch { /* noop */ } finally { setWfBusy(false); }
    }, 400);
    return () => clearTimeout(t);
  }, [patientId, hba1c, ldl, smoker]);

  const model = base?.preferredAscvdModel || "PCE";
  const mkey = METRIC_KEY[model] || "ascvd10yrPct";
  const delta = wf?.delta?.[mkey];

  return (
    <div style={{ display: "grid", gap: 12 }}>
      {/* 서사 */}
      <Card title="임상 서사" tier="ai" right={<ProvenanceBadge tier="ai" />}
        disclaimer="환자 식별정보 없이 전송(비식별) · WeRU.B 참고용 · 임상 판단 대체 아님">
        {nState === "loading" ? <Skeleton height={60} /> :
          nState === "error" ? <EmptyState kind="error" action={<Button onClick={loadNarr}>재시도</Button>} /> : (
            <>
              {(narr?.error || narr?.narrative?.parseError) && (
                <p style={{ font: "var(--t-cap)", color: "var(--warn)" }}>⚠ WeRU.B 서사 형식 오류 · 결정적 요약으로 대체</p>)}
              {/* 깨진 JSON(raw 덤프) 방어: status가 JSON 형태면 무시하고 결정적 summary로 폴백 */}
              {(() => {
                const st = typeof narr?.narrative?.status === "string" ? narr.narrative.status : "";
                const valid = st && !st.trim().startsWith("{") && !st.includes('"status"') && !st.includes('"cautions"');
                const text = valid ? st : (narr?.summary || "");
                return text ? <p style={{ font: "var(--t-body)", margin: "0 0 8px" }}>{text}</p> : null;
              })()}
              {narr?.narrative?.cautions?.length > 0 && (
                <div><span style={{ font: "var(--t-cap)", color: "var(--warn)" }}>주의</span>
                  <List items={narr.narrative.cautions} color="var(--fg)" /></div>)}
              {narr?.narrative?.guidance?.length > 0 && (
                <div style={{ marginTop: 8 }}><span style={{ font: "var(--t-cap)", color: "var(--ok)" }}>권고</span>
                  <List items={narr.narrative.guidance} color="var(--fg)" /></div>)}
              {narr?.citations?.length > 0 && (
                <p style={{ font: "var(--t-cap)", color: "var(--fg-3)", margin: "10px 0 0" }}>
                  근거: {narr.citations.map((c: any, i: number) => <span key={i}>[{i + 1}] {typeof c === "string" ? c : c.title || c.source} </span>)}
                </p>)}
            </>
          )}
      </Card>

      {/* What-if */}
      <Card title="생활습관 What-if" tier="derived" right={<ProvenanceBadge tier="derived" />}>
        <div style={{ display: "grid", gap: 12, gridTemplateColumns: "repeat(auto-fit,minmax(160px,1fr))", alignItems: "end" }}>
          <Slider label="HbA1c" value={hba1c} min={5} max={12} step={0.1} unit="%" onChange={setHba1c} />
          <Slider label="LDL" value={ldl} min={50} max={220} step={1} unit="" onChange={setLdl} />
          <label style={{ display: "flex", alignItems: "center", gap: 8, font: "var(--t-cap)", color: "var(--fg-2)" }}>
            <input type="checkbox" checked={smoker} onChange={(e) => setSmoker(e.target.checked)} style={{ accentColor: "var(--link)" }} /> 흡연
          </label>
          <div style={{ textAlign: "right" }}>
            <span style={{ font: "var(--t-cap)", color: "var(--fg-3)" }}>{model} ASCVD 10년 Δ</span>
            <div className="tnum" style={{ font: "var(--t-h1)", color: delta == null ? "var(--fg-3)" : delta < 0 ? "var(--risk-low)" : delta > 0 ? "var(--risk-high)" : "var(--fg)" }}>
              {wfBusy ? "…" : delta == null ? "—" : `${delta > 0 ? "+" : ""}${Number(delta).toFixed(1)}%p`}
            </div>
          </div>
        </div>
        <p style={{ font: "var(--t-cap)", color: "var(--fg-3)", margin: "10px 0 0" }}>슬라이더 조정 시 위험 델타 즉시 산출 · 참고용</p>
      </Card>

      {/* SBAR */}
      <Card title="SBAR 인계 요약" tier="derived" right={<ProvenanceBadge tier="derived" />}
        disclaimer={sbar?.disclaimer || "참고용 자동 요약 · 임상 판단 대체 아님"}>
        {!sbar?.sbar ? <Skeleton height={80} /> : (
          <div style={{ display: "grid", gap: 6 }}>
            {(["S", "B", "A", "R"] as const).map((k) => (
              <div key={k} style={{ display: "grid", gridTemplateColumns: "20px 1fr", gap: 8 }}>
                <span style={{ font: "var(--t-h2)", color: "var(--link)" }}>{k}</span>
                <span style={{ font: "var(--t-body)", color: "var(--fg)" }}>{sbar.sbar[k] || "—"}</span>
              </div>
            ))}
          </div>
        )}
        <p style={{ font: "var(--t-cap)", color: "var(--fg-3)", margin: "10px 0 0" }}>
          S 상황 · B 배경 · A 평가 · R 권고 — SBAR 표준 인계 형식 · 인계 탭에서 차트 저장 가능
        </p>
      </Card>
    </div>
  );
}
