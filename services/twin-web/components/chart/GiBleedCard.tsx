"use client";

import { useCallback, useEffect, useState } from "react";
import { Card, ProvenanceBadge } from "@/components/ui";
import { maxBand } from "@/lib/riskBand";
import { limitedFetch } from "@/lib/limitedFetch";
import EvidenceDetails from "@/components/chart/EvidenceDetails";
import ClinicalInputs from "@/components/chart/ClinicalInputs";
import CardError from "@/components/chart/CardError";
import CardNote, { Loading, Unavailable, ConsentRequired, MissingInputs, AutoDetected } from "@/components/chart/CardNote";

const api = (p: string) => `/api/twin${p}`;

const BAND = (b: string): [string, string] =>
  b === "high" ? ["var(--risk-high)", "var(--risk-high-bg)"]
    : b === "moderate" ? ["var(--risk-med)", "var(--risk-med-bg)"]
      : ["var(--risk-low)", "var(--risk-low-bg)"];

const LABEL: Record<string, string> = { low: "저위험", moderate: "중등도", high: "고위험" };
const DET_LABEL: Record<string, string> = {
  hepatic_disease: "간질환", cardiac_failure: "심부전", melena: "흑색변", syncope: "실신",
};

/** 상부위장관 출혈 — Glasgow-Blatchford(0–1 외래 가능·개입 필요 예측). 검사·활력·문제목록 자동. 참고용 결정지원. */
export default function GiBleedCard({ patientId, onBand, bandKey, preloaded }:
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
    limitedFetch(api(`/api/v1/patients/${patientId}/gi-bleed-risk${q ? `?${q}` : ""}`))
      .then((r) => r.json()).then((j) => { setD(j?.data ?? null); setState("idle"); })
      .catch(() => setState("error"));
  }, [patientId, q, preloaded]);
  useEffect(() => { load(); }, [load]);

  const topBand = maxBand([d?.glasgowBlatchford?.riskBand]);
  useEffect(() => { if (topBand && onBand && bandKey) onBand(bandKey, topBand); }, [topBand, bandKey, onBand]);

  if (state === "error") return <CardError title="상부위장관 출혈(GBS)" onRetry={load} />;
  const gbs = d?.glasgowBlatchford;
  const [c, bg] = BAND(gbs?.riskBand ?? "low");
  const detected = Object.entries(d?.detectedConditions ?? {})
    .filter(([, v]) => v).map(([k]) => DET_LABEL[k] ?? k);

  return (
    <Card title="상부위장관 출혈(Glasgow-Blatchford)" tier="derived" right={<ProvenanceBadge tier="derived" />}
      disclaimer="참고용 결정지원 · 진단 아님 · 상부위장관 출혈 의심/확진 대상">
      {state === "loading" && <Loading />}
      {state === "idle" && gbs && (
        <div style={{ display: "grid", gap: 8 }}>
          <div style={{ padding: "9px 12px", borderRadius: 10, background: bg, border: `1px solid ${c}` }}>
            <div style={{ display: "flex", alignItems: "baseline", gap: 8, flexWrap: "wrap" }}>
              <span style={{ font: "var(--t-body)", color: c, fontWeight: 700 }}>
                {gbs.score}점/{gbs.maxScore} · {LABEL[gbs.riskBand] ?? gbs.riskBand}
              </span>
              <span style={{ font: "var(--t-cap)", color: "var(--fg-2)" }}>
                urea {gbs.ureaMmolL} mmol/L
              </span>
            </div>
            <div style={{ font: "var(--t-cap)", color: "var(--fg-3)", marginTop: 3 }}>{gbs.note}</div>
          </div>
          {detected.length > 0 && <AutoDetected>문제목록 감지: {detected.join("·")} → 반영</AutoDetected>}
          {gbs.missingInputs?.length > 0 && <MissingInputs items={gbs.missingInputs.join("·")} />}
          {d?.vitalsStatus === "consent_required" && <ConsentRequired fields="SBP/맥박" />}
          <p style={{ font: "var(--t-cap)", color: "var(--fg-3)", margin: 0 }}>
            {gbs.source} · BUN·Hb·활력·문제목록 자동 · 흑색변/실신 임상 입력
          </p>
          <ClinicalInputs appliedQuery={q} onApply={setQ} fields={[
            { name: "melena", label: "흑색변", type: "bool", auto: d?.detectedConditions?.melena ? "감지" : "미감지" },
            { name: "syncope", label: "실신", type: "bool", auto: d?.detectedConditions?.syncope ? "감지" : "미감지" },
            { name: "hepatic_disease", label: "간질환 병력", type: "bool", auto: d?.detectedConditions?.hepatic_disease ? "감지" : "미감지" },
            { name: "cardiac_failure", label: "심부전", type: "bool", auto: d?.detectedConditions?.cardiac_failure ? "감지" : "미감지" },
            { name: "bun", label: "BUN", type: "number", hint: "mg/dL" },
            { name: "urea", label: "요소(urea)", type: "number", hint: "mmol/L·BUN 대신" },
            { name: "hemoglobin", label: "혈색소", type: "number", hint: "g/dL" },
            { name: "sbp", label: "SBP", type: "number", hint: "mmHg" },
            { name: "pulse", label: "맥박", type: "number", hint: "회/분" },
          ]} />
          <EvidenceDetails keys={["giBleed"]} paper="08-gi-bleed" />
        </div>
      )}
      {state === "idle" && !gbs && (
        d?.gbsNote ? <CardNote>{d.gbsNote}</CardNote> : <Unavailable />
      )}
    </Card>
  );
}
