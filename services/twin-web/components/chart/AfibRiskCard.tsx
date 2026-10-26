"use client";

import { useCallback, useEffect, useState } from "react";
import { Card, ProvenanceBadge } from "@/components/ui";
import { maxBand } from "@/lib/riskBand";
import { limitedFetch } from "@/lib/limitedFetch";
import EvidenceDetails from "@/components/chart/EvidenceDetails";
import ClinicalInputs from "@/components/chart/ClinicalInputs";
import CardError from "@/components/chart/CardError";
import { Loading, Unavailable } from "@/components/chart/CardNote";

const api = (p: string) => `/api/twin${p}`;

const BAND = (b: string) =>
  b === "high" ? ["var(--risk-high)", "var(--risk-high-bg)", "고위험"]
    : b === "intermediate" ? ["var(--risk-med)", "var(--risk-med-bg)", "중등도"]
      : ["var(--risk-low)", "var(--risk-low-bg)", "저위험"];

/** 심방세동 항응고 결정지원 — CHA₂DS₂-VASc(뇌졸중)·HAS-BLED(출혈). AF 확진 대상·참고용. */
export default function AfibRiskCard({ patientId, onBand, bandKey, preloaded }:
  { patientId: string; onBand?: (k: string, b: string) => void; bandKey?: string;
    preloaded?: any }) {   // P1b: RiskTab 번들 프리로드(없으면 개별 fetch 폴백)
  const [d, setD] = useState<any>(null);
  const [q, setQ] = useState("");          // U1 임상 입력(이번 조회에만 적용·미저장)
  const [state, setState] = useState<"idle" | "loading" | "error">("idle");

  const load = useCallback(() => {
    if (!q && preloaded !== undefined && preloaded !== null) {   // P1b 번들 프리로드 소비
      setD(preloaded); setState("idle"); return;
    }
    setState("loading");
    limitedFetch(api(`/api/v1/patients/${patientId}/afib-risk${q ? `?${q}` : ""}`))
      .then((r) => r.json()).then((j) => { setD(j?.data ?? null); setState("idle"); })
      .catch(() => setState("error"));
  }, [patientId, q, preloaded]);
  useEffect(() => { load(); }, [load]);

  const topBand = maxBand([d?.cha2ds2Vasc?.riskBand, d?.hasBled?.riskBand]);
  useEffect(() => { if (topBand && onBand && bandKey) onBand(bandKey, topBand); }, [topBand, bandKey, onBand]);

  if (state === "error") return <CardError title="심방세동 항응고 결정지원" onRetry={load} />;
  const cv = d?.cha2ds2Vasc, hb = d?.hasBled;

  return (
    <Card title="심방세동 항응고 결정지원" tier="derived" right={<ProvenanceBadge tier="derived" />}
      disclaimer="심방세동 확진 대상 · 참고용 결정지원 · 진단 아님">
      {state === "loading" && <Loading />}
      {cv === null && state === "idle" && <Unavailable reason="나이·성별" />}
      {cv && (() => {
        const [c, bg, ko] = BAND(cv.riskBand);
        return (
          <div style={{ display: "grid", gap: 10 }}>
            <div style={{ padding: "10px 12px", borderRadius: 10, background: bg, border: `1px solid ${c}` }}>
              <div style={{ display: "flex", alignItems: "baseline", gap: 8, flexWrap: "wrap" }}>
                <span style={{ font: "var(--t-h2)", color: c, fontWeight: 700 }}>CHA₂DS₂-VASc {cv.score}</span>
                <span style={{ font: "var(--t-cap)", color: c, fontWeight: 600 }}>{ko}</span>
                {cv.annualStrokePct != null && (
                  <span className="tnum" style={{ font: "var(--t-cap)", color: "var(--fg-2)" }}>
                    연간 뇌졸중 ~{cv.annualStrokePct}%
                  </span>
                )}
              </div>
              <div style={{ font: "var(--t-cap)", color: "var(--fg-2)", marginTop: 4 }}>{cv.recommendation}</div>
            </div>
            {hb && (() => {
              const [hc, hbg, hko] = BAND(hb.riskBand);
              return (
                <div style={{ padding: "10px 12px", borderRadius: 10, background: hbg, border: `1px solid ${hc}` }}>
                  <div style={{ display: "flex", alignItems: "baseline", gap: 8 }}>
                    <span style={{ font: "var(--t-body)", color: hc, fontWeight: 700 }}>HAS-BLED {hb.score}</span>
                    <span style={{ font: "var(--t-cap)", color: hc, fontWeight: 600 }}>출혈 {hko}</span>
                  </div>
                  <div style={{ font: "var(--t-cap)", color: "var(--fg-3)", marginTop: 4 }}>{hb.note}</div>
                </div>
              );
            })()}
            <p style={{ font: "var(--t-cap)", color: "var(--fg-3)", margin: 0 }}>
              {cv.source} · 조건 자동감지(문제목록)+정정 가능
            </p>
          <ClinicalInputs appliedQuery={q} onApply={setQ} fields={[
            { name: "chf", label: "울혈성 심부전", type: "bool", hint: "C +1" },
            { name: "hypertension", label: "고혈압", type: "bool", hint: "H +1" },
            { name: "diabetes", label: "당뇨", type: "bool", hint: "D +1" },
            { name: "prior_stroke", label: "뇌졸중/TIA/색전 병력", type: "bool", hint: "S₂ +2 · HAS-BLED 공용" },
            { name: "vascular_disease", label: "혈관질환", type: "bool", hint: "V +1" },
            { name: "bleeding_history", label: "출혈력/소인", type: "bool", hint: "HAS-BLED" },
            { name: "abnormal_liver", label: "비정상 간기능", type: "bool", hint: "HAS-BLED" },
            { name: "labile_inr", label: "불안정 INR(TTR<60%)", type: "bool", hint: "HAS-BLED" },
            { name: "antiplatelet_nsaid", label: "항혈소판/NSAID", type: "bool", hint: "HAS-BLED" },
            { name: "alcohol_excess", label: "과음(≥8잔/주)", type: "bool", hint: "HAS-BLED" },
          ]} />
          <EvidenceDetails keys={["cha2ds2vasc", "hasbled"]} paper="03-afib" />
          </div>
        );
      })()}
    </Card>
  );
}
