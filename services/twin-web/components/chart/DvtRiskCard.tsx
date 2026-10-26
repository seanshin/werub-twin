"use client";

import { useCallback, useEffect, useState } from "react";
import { Card, ProvenanceBadge } from "@/components/ui";
import { maxBand } from "@/lib/riskBand";
import { limitedFetch } from "@/lib/limitedFetch";
import EvidenceDetails from "@/components/chart/EvidenceDetails";
import ClinicalInputs from "@/components/chart/ClinicalInputs";
import CardError from "@/components/chart/CardError";
import { Loading, AutoDetected } from "@/components/chart/CardNote";

const api = (p: string) => `/api/twin${p}`;

const BAND = (b: string): [string, string] =>
  b === "high" ? ["var(--risk-high)", "var(--risk-high-bg)"]
    : b === "moderate" ? ["var(--risk-med)", "var(--risk-med-bg)"]
      : ["var(--risk-low)", "var(--risk-low-bg)"];

const TIER: Record<string, string> = { low: "저위험", moderate: "중등도", high: "고위험" };

/** 심부정맥혈전 사전확률 — Wells DVT. 문제목록 자동, 임상 항목 입력. 참고용 사전확률. */
export default function DvtRiskCard({ patientId, onBand, bandKey, preloaded }:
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
    limitedFetch(api(`/api/v1/patients/${patientId}/dvt-risk${q ? `?${q}` : ""}`))
      .then((r) => r.json()).then((j) => { setD(j?.data ?? null); setState("idle"); })
      .catch(() => setState("error"));
  }, [patientId, q, preloaded]);
  useEffect(() => { load(); }, [load]);

  const topBand = maxBand([d?.wellsDvt?.threeTier]);
  useEffect(() => { if (topBand && onBand && bandKey) onBand(bandKey, topBand); }, [topBand, bandKey, onBand]);

  if (state === "error") return <CardError title="심부정맥혈전 사전확률(Wells DVT)" onRetry={load} />;
  const w = d?.wellsDvt;
  const [c, bg] = BAND(w?.threeTier ?? "low");

  return (
    <Card title="심부정맥혈전 사전확률(Wells DVT)" tier="derived" right={<ProvenanceBadge tier="derived" />}
      disclaimer="참고용 사전확률 · 진단 아님 · 확진은 압박초음파 · 임상 항목은 임상 입력">
      {state === "loading" && <Loading />}
      {state === "idle" && w && (
        <div style={{ display: "grid", gap: 8 }}>
          <div style={{ padding: "9px 12px", borderRadius: 10, background: bg, border: `1px solid ${c}` }}>
            <div style={{ display: "flex", alignItems: "baseline", gap: 8, flexWrap: "wrap" }}>
              <span style={{ font: "var(--t-body)", color: c, fontWeight: 700 }}>
                {w.score}점 · {TIER[w.threeTier] ?? w.threeTier}
              </span>
              <span style={{ font: "var(--t-cap)", color: "var(--fg-2)" }}>
                {w.twoTier === "likely" ? "DVT 가능성 높음" : "DVT 가능성 낮음"}(2단계)
              </span>
            </div>
            <div style={{ font: "var(--t-cap)", color: "var(--fg-3)", marginTop: 3 }}>{w.recommendation}</div>
          </div>
          {(d?.detected?.malignancy || d?.detected?.prior_dvt) && (
            <AutoDetected>{[d.detected.malignancy && "악성종양", d.detected.prior_dvt && "과거 DVT"].filter(Boolean).join("·")}</AutoDetected>
          )}
          <p style={{ font: "var(--t-cap)", color: "var(--fg-3)", margin: 0 }}>
            {w.source} · 암·과거 DVT 자동 · 임상 항목 입력
          </p>
          <ClinicalInputs appliedQuery={q} onApply={setQ} fields={[
            { name: "paralysis_immobilization", label: "하지 마비/부동(석고)", type: "bool" },
            { name: "bedridden_surgery", label: "최근(≤12주) 와상/대수술", type: "bool" },
            { name: "tenderness", label: "심부정맥 주행 압통", type: "bool" },
            { name: "leg_swollen", label: "다리 전체 부종", type: "bool" },
            { name: "calf_swelling", label: "종아리 둘레 >3cm 차", type: "bool" },
            { name: "pitting_edema", label: "함요부종(증상측)", type: "bool" },
            { name: "collateral_veins", label: "측부 표재정맥", type: "bool" },
            { name: "alternative_dx", label: "대체진단 동등 이상 유력", type: "bool", hint: "−2" },
            { name: "active_cancer", label: "활동성 암", type: "bool", auto: d?.detected?.malignancy ? "감지" : "미감지" },
            { name: "prior_dvt", label: "과거 DVT", type: "bool", auto: d?.detected?.prior_dvt ? "감지" : "미감지" },
          ]} />
          <EvidenceDetails keys={["wellsdvt"]} paper="04-vte" />
        </div>
      )}
    </Card>
  );
}
