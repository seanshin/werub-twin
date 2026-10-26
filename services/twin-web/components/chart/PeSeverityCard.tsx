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
  b === "high" || b === "very_high" ? ["var(--risk-high)", "var(--risk-high-bg)"]
    : b === "intermediate" ? ["var(--risk-med)", "var(--risk-med-bg)"]
      : ["var(--risk-low)", "var(--risk-low-bg)"];

const SPESI_LABEL: Record<string, string> = { low: "저위험", high: "고위험" };

/** PE 중증도 — sPESI/PESI(확진 PE 30일 사망) + 2026 AHA/ACC Category A–E. 참고용 결정지원. */
export default function PeSeverityCard({ patientId, onBand, bandKey, preloaded }:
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
    limitedFetch(api(`/api/v1/patients/${patientId}/pe-severity${q ? `?${q}` : ""}`))
      .then((r) => r.json()).then((j) => { setD(j?.data ?? null); setState("idle"); })
      .catch(() => setState("error"));
  }, [patientId, q, preloaded]);
  useEffect(() => { load(); }, [load]);

  const topBand = maxBand([d?.spesi?.riskBand]);
  useEffect(() => { if (topBand && onBand && bandKey) onBand(bandKey, topBand); }, [topBand, bandKey, onBand]);

  if (state === "error") return <CardError title="PE 중증도(sPESI · AHA/ACC 2026)" onRetry={load} />;
  const sp = d?.spesi, p = d?.pesi, cat = d?.category;
  const [c, bg] = BAND(sp?.riskBand ?? "low");

  return (
    <Card title="PE 중증도(sPESI · AHA/ACC 2026)" tier="derived" right={<ProvenanceBadge tier="derived" />}
      disclaimer="참고용 결정지원 · 진단 아님 · 확진 PE 대상(사전확률은 Wells) · 혈역학·트로포닌·RV는 임상 입력">
      {state === "loading" && <Loading />}
      {state === "idle" && sp && (
        <div style={{ display: "grid", gap: 8 }}>
          <div style={{ padding: "9px 12px", borderRadius: 10, background: bg, border: `1px solid ${c}` }}>
            <div style={{ display: "flex", alignItems: "baseline", gap: 8, flexWrap: "wrap" }}>
              <span style={{ font: "var(--t-body)", color: c, fontWeight: 700 }}>
                sPESI {sp.score}점 · {SPESI_LABEL[sp.riskBand] ?? sp.riskBand}
              </span>
              <span style={{ font: "var(--t-cap)", color: "var(--fg-2)" }}>
                30일 사망률 ~{sp.mortality30dPct}%{p ? ` · PESI ${p.score}점(${p.pesiClass}등급)` : ""}
              </span>
            </div>
            {cat?.category && (
              <div style={{ font: "var(--t-cap)", color: "var(--fg-2)", marginTop: 3 }}>
                <b>Category {cat.label}</b> — {cat.disposition}
              </div>
            )}
          </div>
          {cat?.note && <CardNote>{cat.note}</CardNote>}
          {d?.hypotensionUnclassified && <CardNote>SBP&lt;90 관측 — D/E 감별은 혈역학 임상 입력 필요</CardNote>}
          {(d?.detected?.cancer || d?.detected?.chronic_lung || d?.detected?.heart_failure || d?.detected?.altered_mental) && (
            <AutoDetected>
              {[d.detected.cancer && "암", d.detected.heart_failure && "심부전",
                d.detected.chronic_lung && "만성폐질환", d.detected.altered_mental && "의식변화"]
                .filter(Boolean).join("·")} → 문제목록/의식 반영
            </AutoDetected>
          )}
          {sp.missingInputs?.length > 0 && <MissingInputs items={sp.missingInputs.join("·")} />}
          {d?.vitalsStatus === "consent_required" && <ConsentRequired fields="HR/혈압/SpO2 등 활력" />}
          <p style={{ font: "var(--t-cap)", color: "var(--fg-3)", margin: 0 }}>
            {sp.source} · {cat?.source ?? ""} · 활력·문제목록 자동 · 혈역학/트로포닌/RV 임상 입력
          </p>
          <ClinicalInputs appliedQuery={q} onApply={setQ} fields={[
            { name: "symptomatic", label: "증상 여부", type: "bool", hint: "아니오=Category A 후보" },
            { name: "troponin_elevated", label: "트로포닌 상승", type: "bool", hint: "C 서브분류" },
            { name: "rv_dysfunction", label: "RV 확장/기능저하", type: "bool", hint: "심초음파/CT" },
            { name: "hypotension_transient", label: "일과성 저혈압", type: "bool", hint: "D — 기본: 아니오" },
            { name: "hypoperfusion", label: "관류저하(젖산↑ 등)", type: "bool", hint: "D2 — 기본: 아니오" },
            { name: "hypotension_persistent", label: "지속 저혈압", type: "bool", hint: "E1 — 기본: 아니오" },
            { name: "refractory_shock", label: "불응성 쇼크/심정지", type: "bool", hint: "E2 — 기본: 아니오" },
            { name: "respiratory_compromise", label: "호흡 수식어 R", type: "bool", auto: d?.respiratoryAutoDetected ? "감지" : "미감지" },
            { name: "cancer", label: "암 병력", type: "bool", auto: d?.detected?.cancer ? "감지" : "미감지" },
            { name: "heart_failure", label: "심부전", type: "bool", auto: d?.detected?.heart_failure ? "감지" : "미감지" },
            { name: "chronic_lung", label: "만성폐질환", type: "bool", auto: d?.detected?.chronic_lung ? "감지" : "미감지" },
            { name: "altered_mental", label: "의식변화", type: "bool", auto: d?.detected?.altered_mental ? "감지" : "미감지" },
            { name: "hr", label: "HR", type: "number", hint: "회/분" },
            { name: "sbp", label: "SBP", type: "number", hint: "mmHg" },
            { name: "resp_rate", label: "호흡수", type: "number", hint: "회/분" },
            { name: "temp", label: "체온", type: "number", hint: "℃" },
            { name: "spo2", label: "SpO₂", type: "number", hint: "%" },
          ]} />
          <EvidenceDetails keys={["spesi", "pesi", "peCategory"]} paper="04-vte" />
        </div>
      )}
      {state === "idle" && !sp && (
        d?.severityNote ? <CardNote>{d.severityNote}</CardNote> : <Unavailable />
      )}
    </Card>
  );
}
