"use client";

import { useCallback, useEffect, useState } from "react";
import { Card, ProvenanceBadge } from "@/components/ui";
import { maxBand } from "@/lib/riskBand";
import EvidenceDetails from "@/components/chart/EvidenceDetails";
import ClinicalInputs from "@/components/chart/ClinicalInputs";
import CardError from "@/components/chart/CardError";
import { limitedFetch } from "@/lib/limitedFetch";
import CardNote, { Loading } from "@/components/chart/CardNote";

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

const FIB_LABEL: Record<string, string> = { low: "저위험", intermediate: "미결정", high: "고위험" };
const MELD_LABEL: Record<string, string> = { low: "저위험", moderate: "중등도", high: "고위험" };

/** 간질환 위험 — FIB-4(섬유화 선별)·MELD-Na(말기 간질환 중증도). 검사값 자동 계산. 참고용 결정지원. */
export default function LiverRiskCard({ patientId, onBand, bandKey, preloaded }:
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
    limitedFetch(api(`/api/v1/patients/${patientId}/liver-risk${q ? `?${q}` : ""}`))
      .then((r) => r.json()).then((j) => { setD(j?.data ?? null); setState("idle"); })
      .catch(() => setState("error"));
  }, [patientId, q, preloaded]);
  useEffect(() => { load(); }, [load]);

  const topBand = maxBand([d?.fib4?.riskBand, d?.apri?.riskBand, d?.meldNa?.riskBand, d?.childPugh?.riskBand]);
  useEffect(() => { if (topBand && onBand && bandKey) onBand(bandKey, topBand); }, [topBand, bandKey, onBand]);

  if (state === "error") return <CardError title="간질환 위험(FIB-4·MELD·Child-Pugh)" onRetry={load} />;
  const fib = d?.fib4, apri = d?.apri, meld = d?.meldNa, meld3 = d?.meld3, cp = d?.childPugh;

  return (
    <Card title="간질환 위험(FIB-4 · MELD-Na)" tier="derived" right={<ProvenanceBadge tier="derived" />}
      disclaimer="참고용 결정지원 · 진단 아님 · FIB-4=선별(확진 아님) · MELD-Na=간경변/말기 대상">
      {state === "loading" && <Loading />}
      {state === "idle" && (
        <div style={{ display: "grid", gap: 8 }}>
          {fib && <Row title="간섬유화(FIB-4)" band={fib.riskBand}
            headline={`${fib.score} · ${FIB_LABEL[fib.riskBand] ?? fib.riskBand}${fib.ageAdjusted ? " (≥65 보정)" : ""}`}
            note={fib.note} />}
          {apri && <Row title="간섬유화(APRI)" band={apri.riskBand}
            headline={`${apri.score} · ${FIB_LABEL[apri.riskBand] ?? apri.riskBand}`} note={apri.note} />}
          {d?.fibrosisConcordant === false && (
            <CardNote tone="warn">FIB-4·APRI 불일치 — 2차 검사(탄성초음파·ELF)로 확인 권장</CardNote>
          )}
          {meld3 && <Row title="말기 간질환(MELD 3.0 · 현 표준)" band={meld3.riskBand}
            headline={`${meld3.score}점 · 3개월 사망률 ~${meld3.mortality3moPct}%`} note={meld3.note} />}
          {meld && <Row title={meld3 ? "MELD-Na(2016 · 레거시)" : "말기 간질환(MELD-Na)"} band={meld.riskBand}
            headline={`${meld.score}점 · ~${meld.mortality3moPct}%`} note={meld3 ? "MELD 3.0 대비 참고" : meld.note} />}
          {d?.childPughHis && (
            <Row title="간경변 등급(Child-Pugh · HIS)" band={String(d.childPughHis.childClass).toUpperCase() === "C" ? "high" : String(d.childPughHis.childClass).toUpperCase() === "B" ? "moderate" : "low"}
              headline={`Class ${d.childPughHis.childClass} · ${d.childPughHis.score}점`}
              note={`HIS 계산(권위) · MELD ${d.childPughHis.meld ?? "—"} · 복수 ${d.childPughHis.ascites ?? "—"}${d.childPughHis.asOf ? ` · 측정 ${String(d.childPughHis.asOf).slice(0, 10)}` : ""}`} />
          )}
          {cp && <Row title={d?.childPughHis ? "간경변 등급(Child-Pugh · 트윈 파생)" : "간경변 등급(Child-Pugh)"} band={cp.riskBand}
            headline={`Class ${cp.childClass} · ${cp.score}점`} note={cp.note} />}
          {d?.childPughMismatch && (
            <CardNote tone="warn">HIS 권위 등급과 트윈 파생 등급 불일치 — 입력값(복수·뇌증 등급) 확인 권장</CardNote>
          )}
          {cp && d?.childPughUngraded?.length > 0 && (
            <CardNote tone="warn">
              {d.childPughUngraded.join("·")} 감지됨 — 등급 미입력(none 가정), 점수 과소평가 가능. 임상 등급 확인 필요
            </CardNote>
          )}
          {!fib && d?.fib4Note && <CardNote>{d.fib4Note}</CardNote>}
          {!meld && d?.meldNote && <CardNote>{d.meldNote}</CardNote>}
          {(fib || apri || meld || cp) && (
            <p style={{ font: "var(--t-cap)", color: "var(--fg-3)", margin: 0 }}>
              FIB-4/APRI(섬유화) · MELD-Na(말기) · Child-Pugh(간경변 등급·복수·뇌증 입력) · 검사값 자동
            </p>
          )}
          <ClinicalInputs appliedQuery={q} onApply={setQ} fields={[
            { name: "ascites", label: "복수", type: "choice", hint: "Child-Pugh", options: [
              { value: "none", label: "없음(1)" }, { value: "slight", label: "경도(2)" }, { value: "moderate", label: "중등도+(3)" }] },
            { name: "encephalopathy", label: "간성뇌증", type: "choice", hint: "Child-Pugh", options: [
              { value: "none", label: "없음(1)" }, { value: "grade1-2", label: "Grade I–II(2)" }, { value: "grade3-4", label: "Grade III–IV(3)" }] },
            { name: "dialysis_twice_week", label: "주2회 투석", type: "bool", hint: "MELD Cr=4.0" },
            { name: "ast", label: "AST", type: "number", hint: "U/L" },
            { name: "alt", label: "ALT", type: "number", hint: "U/L" },
            { name: "platelets", label: "혈소판", type: "number", hint: "10⁹/L" },
            { name: "bilirubin", label: "총빌리루빈", type: "number", hint: "mg/dL" },
            { name: "inr", label: "INR", type: "number" },
            { name: "sodium", label: "Na", type: "number", hint: "mEq/L" },
            { name: "albumin", label: "알부민", type: "number", hint: "g/dL" },
          ]} />
          <EvidenceDetails keys={["fib4", "apri", "meld3", "meldna", "childpugh"]} paper="06-liver" />
        </div>
      )}
    </Card>
  );
}
