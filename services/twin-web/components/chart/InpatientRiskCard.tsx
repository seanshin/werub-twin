"use client";

import { useCallback, useEffect, useState } from "react";
import { Card, ProvenanceBadge } from "@/components/ui";
import { maxBand } from "@/lib/riskBand";
import { limitedFetch } from "@/lib/limitedFetch";
import EvidenceDetails from "@/components/chart/EvidenceDetails";
import ClinicalInputs from "@/components/chart/ClinicalInputs";
import CardError from "@/components/chart/CardError";
import { Loading } from "@/components/chart/CardNote";

const api = (p: string) => `/api/twin${p}`;

const BAND = (b: string): [string, string] =>
  b === "high" ? ["var(--risk-high)", "var(--risk-high-bg)"]
    : b === "moderate" || b === "intermediate" ? ["var(--risk-med)", "var(--risk-med-bg)"]
      : ["var(--risk-low)", "var(--risk-low-bg)"];

function Row({ title, band, headline, note }: { title: string; band: string; headline: string; note?: string }) {
  const [c, bg] = BAND(band);
  return (
    <div style={{ padding: "9px 12px", borderRadius: 10, background: bg, border: `1px solid ${c}` }}>
      <div style={{ display: "flex", alignItems: "baseline", gap: 8, flexWrap: "wrap" }}>
        <span style={{ font: "var(--t-cap)", color: "var(--fg-2)", fontWeight: 600 }}>{title}</span>
        <span style={{ font: "var(--t-body)", color: c, fontWeight: 700 }}>{headline}</span>
      </div>
      {note && <div style={{ font: "var(--t-cap)", color: "var(--fg-3)", marginTop: 3 }}>{note}</div>}
    </div>
  );
}

/** 입원 위험 묶음 — VTE(Padua)·급성신손상(KDIGO)·섬망(AWOL). 참고용 결정지원. */
export default function InpatientRiskCard({ patientId, onBand, bandKey, preloaded }:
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
    limitedFetch(api(`/api/v1/patients/${patientId}/inpatient-risk${q ? `?${q}` : ""}`))
      .then((r) => r.json()).then((j) => { setD(j?.data ?? null); setState("idle"); })
      .catch(() => setState("error"));
  }, [patientId, q, preloaded]);
  useEffect(() => { load(); }, [load]);

  const topBand = maxBand([d?.vte?.riskBand, d?.aki?.riskBand, d?.delirium?.riskBand]);
  useEffect(() => { if (topBand && onBand && bandKey) onBand(bandKey, topBand); }, [topBand, bandKey, onBand]);

  if (state === "error") return <CardError title="입원 위험(Padua·AKI·AWOL)" onRetry={load} />;
  const vte = d?.vte, aki = d?.aki, del = d?.delirium;

  return (
    <Card title="입원 위험(예방·모니터링)" tier="derived" right={<ProvenanceBadge tier="derived" />}
      disclaimer="참고용 결정지원 · 진단 아님 · 일부 항목 임상 입력 필요">
      {state === "loading" && <Loading />}
      {state === "idle" && (
        <div style={{ display: "grid", gap: 8 }}>
          {vte && <Row title="VTE(Padua)" band={vte.riskBand}
            headline={`${vte.score}점 ${vte.riskBand === "high" ? "고위험" : "저위험"}`} note={vte.recommendation} />}
          {aki && aki.stage > 0 && <Row title="급성신손상(KDIGO)" band={aki.riskBand}
            headline={`Stage ${aki.stage}`} note={aki.note} />}
          {aki && aki.stage === 0 && <Row title="급성신손상(KDIGO)" band="none"
            headline="기준 미충족" note={aki.note} />}
          {del && <Row title="섬망(AWOL)" band={del.riskBand}
            headline={`${del.score}점 · 발생률 ~${del.deliriumIncidencePct}%`} note={del.note} />}
          <p style={{ font: "var(--t-cap)", color: "var(--fg-3)", margin: 0 }}>
            {vte?.source} · KDIGO 2012 · AWOL(Douglas 2013) · 자동감지+정정
          </p>
          <ClinicalInputs appliedQuery={q} onApply={setQ} fields={[
            { name: "reduced_mobility", label: "거동 제한", type: "bool", hint: "Padua +3" },
            { name: "recent_trauma_surgery", label: "최근(≤1M) 외상/수술", type: "bool", hint: "Padua +2" },
            { name: "hormonal_treatment", label: "호르몬 치료", type: "bool", hint: "Padua +1" },
            { name: "bmi", label: "BMI", type: "number", hint: "≥30 Padua +1" },
            { name: "cannot_spell_world_backward", label: "WORLD 역철자 실패", type: "bool", hint: "AWOL" },
            { name: "disoriented", label: "장소 지남력 저하", type: "bool", hint: "AWOL" },
            { name: "illness_severe", label: "중등도+ 질병중증도", type: "bool", hint: "AWOL·간호 평가" },
          ]} />
          <EvidenceDetails keys={["padua", "aki", "awol"]} />
        </div>
      )}
    </Card>
  );
}
