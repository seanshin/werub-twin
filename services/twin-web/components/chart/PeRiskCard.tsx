"use client";

import { useCallback, useEffect, useState } from "react";
import { Card, ProvenanceBadge } from "@/components/ui";
import { maxBand } from "@/lib/riskBand";
import { limitedFetch } from "@/lib/limitedFetch";
import EvidenceDetails from "@/components/chart/EvidenceDetails";
import ClinicalInputs from "@/components/chart/ClinicalInputs";
import CardError from "@/components/chart/CardError";
import { Loading, ConsentRequired, AutoDetected } from "@/components/chart/CardNote";

const api = (p: string) => `/api/twin${p}`;

const BAND = (b: string): [string, string] =>
  b === "high" ? ["var(--risk-high)", "var(--risk-high-bg)"]
    : b === "moderate" ? ["var(--risk-med)", "var(--risk-med-bg)"]
      : ["var(--risk-low)", "var(--risk-low-bg)"];

const TIER: Record<string, string> = { low: "저위험", moderate: "중등도", high: "고위험" };

/** 폐색전 사전확률 — Wells PE. 문제목록·활력 자동, 임상 항목 입력. 참고용 사전확률. */
export default function PeRiskCard({ patientId, onBand, bandKey, preloaded }:
  { patientId: string; onBand?: (k: string, b: string) => void; bandKey?: string;
    preloaded?: any }) {   // P1b: RiskTab 번들 프리로드(없으면 개별 fetch 폴백)
  const [d, setD] = useState<any>(null);
  const [q, setQ] = useState("");          // U1 임상 입력(이번 조회에만 적용·미저장)
  const [state, setState] = useState<"idle" | "loading" | "error">("loading");

  const load = useCallback(() => {
    if (!q && preloaded !== undefined && preloaded !== null) {   // P1b 번들 프리로드 소비
      setD(preloaded); setState("idle"); return;
    }
    setState("loading");
    limitedFetch(api(`/api/v1/patients/${patientId}/pe-risk${q ? `?${q}` : ""}`))
      .then((r) => r.json()).then((j) => { setD(j?.data ?? null); setState("idle"); })
      .catch(() => setState("error"));
  }, [patientId, q, preloaded]);
  useEffect(() => { load(); }, [load]);

  const topBand = maxBand([d?.wellsPe?.threeTier]);
  useEffect(() => { if (topBand && onBand && bandKey) onBand(bandKey, topBand); }, [topBand, bandKey, onBand]);

  if (state === "error") return <CardError title="폐색전 사전확률(Wells PE)" onRetry={load} />;
  const w = d?.wellsPe;
  const [c, bg] = BAND(w?.threeTier ?? "low");

  return (
    <Card title="폐색전 사전확률(Wells PE)" tier="derived" right={<ProvenanceBadge tier="derived" />}
      disclaimer="참고용 사전확률 · 진단 아님 · 확진은 D-dimer/CT · 임상 항목은 임상 입력">
      {state === "loading" && <Loading />}
      {state === "idle" && w && (
        <div style={{ display: "grid", gap: 8 }}>
          <div style={{ padding: "9px 12px", borderRadius: 10, background: bg, border: `1px solid ${c}` }}>
            <div style={{ display: "flex", alignItems: "baseline", gap: 8, flexWrap: "wrap" }}>
              <span style={{ font: "var(--t-body)", color: c, fontWeight: 700 }}>
                {w.score}점 · {TIER[w.threeTier] ?? w.threeTier}
              </span>
              <span style={{ font: "var(--t-cap)", color: "var(--fg-2)" }}>
                {w.twoTier === "likely" ? "PE 가능성 높음" : "PE 가능성 낮음"}(2단계)
              </span>
            </div>
            <div style={{ font: "var(--t-cap)", color: "var(--fg-3)", marginTop: 3 }}>{w.recommendation}</div>
          </div>
          {(d?.detected?.malignancy || d?.detected?.prior_vte || d?.detected?.recent_surgery) && (
            <AutoDetected>{[d.detected.malignancy && "악성종양", d.detected.prior_vte && "과거 VTE", d.detected.recent_surgery && "최근 수술"].filter(Boolean).join("·")}</AutoDetected>
          )}
          {d?.vitalsStatus === "consent_required" && <ConsentRequired fields="HR>100" />}
          <p style={{ font: "var(--t-cap)", color: "var(--fg-3)", margin: 0 }}>
            {w.source} · 암·과거 VTE 자동 · 임상 항목 입력
          </p>
          <ClinicalInputs appliedQuery={q} onApply={setQ} fields={[
            { name: "clinical_dvt_signs", label: "임상적 DVT 징후", type: "bool", hint: "+3" },
            { name: "pe_top_diagnosis", label: "PE가 최우선 진단", type: "bool", hint: "+3" },
            { name: "tachycardia", label: "HR>100", type: "bool", hint: "+1.5 · 활력 자동" },
            { name: "immobilization_surgery", label: "부동/수술(≤4주)", type: "bool", auto: d?.detected?.recent_surgery ? "감지" : "미감지" },
            { name: "prior_vte", label: "과거 PE/DVT", type: "bool", auto: d?.detected?.prior_vte ? "감지" : "미감지" },
            { name: "hemoptysis", label: "객혈", type: "bool", hint: "+1" },
            { name: "malignancy", label: "활동성 암", type: "bool", auto: d?.detected?.malignancy ? "감지" : "미감지" },
          ]} />
          <EvidenceDetails keys={["wellspe"]} paper="04-vte" />
        </div>
      )}
    </Card>
  );
}
