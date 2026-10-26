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

const LABEL: Record<string, string> = { low: "저위험", moderate: "경계", high: "고위험" };

/** 급성 췌장염 — BISAP(입원 24h 조기 사망위험). BUN·WBC·활력·의식 자동, 흉수 임상 입력. 참고용 결정지원. */
export default function PancreatitisCard({ patientId, onBand, bandKey, preloaded }:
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
    limitedFetch(api(`/api/v1/patients/${patientId}/pancreatitis-risk${q ? `?${q}` : ""}`))
      .then((r) => r.json()).then((j) => { setD(j?.data ?? null); setState("idle"); })
      .catch(() => setState("error"));
  }, [patientId, q, preloaded]);
  useEffect(() => { load(); }, [load]);

  const topBand = maxBand([d?.bisap?.riskBand]);
  useEffect(() => { if (topBand && onBand && bandKey) onBand(bandKey, topBand); }, [topBand, bandKey, onBand]);

  if (state === "error") return <CardError title="급성 췌장염(BISAP)" onRetry={load} />;
  const b = d?.bisap;
  const [c, bg] = BAND(b?.riskBand ?? "low");

  return (
    <Card title="급성 췌장염(BISAP)" tier="derived" right={<ProvenanceBadge tier="derived" />}
      disclaimer="참고용 결정지원 · 진단 아님 · 급성 췌장염 확진·입원 24h 내 값 대상">
      {state === "loading" && <Loading />}
      {state === "idle" && b && (
        <div style={{ display: "grid", gap: 8 }}>
          <div style={{ padding: "9px 12px", borderRadius: 10, background: bg, border: `1px solid ${c}` }}>
            <div style={{ display: "flex", alignItems: "baseline", gap: 8, flexWrap: "wrap" }}>
              <span style={{ font: "var(--t-body)", color: c, fontWeight: 700 }}>
                {b.score}점/{b.maxScore} · {LABEL[b.riskBand] ?? b.riskBand}
              </span>
              {b.sirsCount != null && (
                <span style={{ font: "var(--t-cap)", color: "var(--fg-2)" }}>
                  SIRS {b.sirsCount}/{b.sirsEvaluated}평가
                </span>
              )}
            </div>
            <div style={{ font: "var(--t-cap)", color: "var(--fg-3)", marginTop: 3 }}>{b.note}</div>
          </div>
          {d?.mentalAutoDetected && <AutoDetected>HIS GCS/ACVPU → 의식변화 반영</AutoDetected>}
          {d?.pleuralEffusionDetected && <AutoDetected>문제목록 흉수 감지 → 반영(영상 확인 권고)</AutoDetected>}
          {b.missingInputs?.length > 0 && <MissingInputs items={b.missingInputs.join("·")} />}
          {d?.vitalsStatus === "consent_required" && <ConsentRequired fields="체온/맥박/호흡수" />}
          <p style={{ font: "var(--t-cap)", color: "var(--fg-3)", margin: 0 }}>
            {b.source} · BUN·WBC·활력·의식 자동 · 흉수 임상 입력
          </p>
          <ClinicalInputs appliedQuery={q} onApply={setQ} fields={[
            { name: "pleural_effusion", label: "흉수(영상)", type: "bool", auto: d?.pleuralEffusionDetected ? "감지" : "미감지" },
            { name: "impaired_mental", label: "의식변화(GCS<15)", type: "bool", auto: d?.mentalAutoDetected ? "감지" : "미감지" },
            { name: "sirs", label: "SIRS≥2(직접 판정)", type: "bool" },
            { name: "bun", label: "BUN", type: "number", hint: "mg/dL" },
            { name: "wbc", label: "WBC", type: "number", hint: "×10³/µL" },
            { name: "temperature", label: "체온", type: "number", hint: "℃" },
            { name: "pulse", label: "맥박", type: "number", hint: "회/분" },
            { name: "resp_rate", label: "호흡수", type: "number", hint: "회/분" },
          ]} />
          <EvidenceDetails keys={["bisap"]} paper="09-pancreatitis" />
        </div>
      )}
      {state === "idle" && !b && (
        d?.bisapNote ? <CardNote>{d.bisapNote}</CardNote> : <Unavailable />
      )}
    </Card>
  );
}
