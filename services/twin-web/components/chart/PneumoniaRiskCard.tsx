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
    : b === "moderate" || b === "intermediate" ? ["var(--risk-med)", "var(--risk-med-bg)"]
      : ["var(--risk-low)", "var(--risk-low-bg)"];

const LABEL: Record<string, string> = { low: "저위험", moderate: "중등도", high: "고위험" };

/** 폐렴 중증도 — CURB-65(CAP·입원/ICU 결정). BUN·활력·나이 자동, 착란 임상 입력. 참고용 결정지원. */
export default function PneumoniaRiskCard({ patientId, onBand, bandKey, preloaded }:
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
    limitedFetch(api(`/api/v1/patients/${patientId}/pneumonia-risk${q ? `?${q}` : ""}`))
      .then((r) => r.json()).then((j) => { setD(j?.data ?? null); setState("idle"); })
      .catch(() => setState("error"));
  }, [patientId, q, preloaded]);
  useEffect(() => { load(); }, [load]);

  const topBand = maxBand([d?.curb65?.riskBand]);
  useEffect(() => { if (topBand && onBand && bandKey) onBand(bandKey, topBand); }, [topBand, bandKey, onBand]);

  if (state === "error") return <CardError title="폐렴 중증도(CURB-65)" onRetry={load} />;
  const curb = d?.curb65;
  const [c, bg] = BAND(curb?.riskBand ?? "low");

  return (
    <Card title="폐렴 중증도(CURB-65)" tier="derived" right={<ProvenanceBadge tier="derived" />}
      disclaimer="참고용 결정지원 · 진단 아님 · CAP 대상 · 착란은 임상 입력">
      {state === "loading" && <Loading />}
      {state === "idle" && curb && (
        <div style={{ display: "grid", gap: 8 }}>
          <div style={{ padding: "9px 12px", borderRadius: 10, background: bg, border: `1px solid ${c}` }}>
            <div style={{ display: "flex", alignItems: "baseline", gap: 8, flexWrap: "wrap" }}>
              <span style={{ font: "var(--t-body)", color: c, fontWeight: 700 }}>
                {curb.score}점 · {LABEL[curb.riskBand] ?? curb.riskBand}
              </span>
              <span style={{ font: "var(--t-cap)", color: "var(--fg-2)" }}>
                30일 사망률 ~{curb.mortality30dPct}%
              </span>
            </div>
            <div style={{ font: "var(--t-cap)", color: "var(--fg-3)", marginTop: 3 }}>{curb.disposition}</div>
          </div>
          {d?.confusionAutoDetected && <AutoDetected>급성 착란/섬망 → 착란 반영</AutoDetected>}
          {curb.missingInputs?.length > 0 && <MissingInputs items={curb.missingInputs.join("·")} />}
          {d?.vitalsStatus === "consent_required" && <ConsentRequired fields="RR/혈압" />}
          <p style={{ font: "var(--t-cap)", color: "var(--fg-3)", margin: 0 }}>
            {curb.source} · BUN·활력·나이 자동 · 착란 임상 입력
          </p>
          <ClinicalInputs appliedQuery={q} onApply={setQ} fields={[
            { name: "confusion", label: "착란", type: "bool", auto: d?.confusionAutoDetected ? "감지" : "미감지" },
            { name: "urea_high", label: "요소↑(urea>7 mmol/L)", type: "bool", hint: "mmol/L 검사 시" },
            { name: "bun", label: "BUN", type: "number", hint: "mg/dL" },
            { name: "resp_rate", label: "호흡수", type: "number", hint: "회/분" },
            { name: "sbp", label: "SBP", type: "number", hint: "mmHg" },
            { name: "dbp", label: "DBP", type: "number", hint: "mmHg" },
          ]} />
          <EvidenceDetails keys={["curb65"]} paper="07-pneumonia" />
        </div>
      )}
      {state === "idle" && !curb && (
        d?.curbNote ? <CardNote>{d.curbNote}</CardNote> : <Unavailable />
      )}
    </Card>
  );
}
