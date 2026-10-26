"use client";

import { useCallback, useEffect, useState } from "react";
import { Card, ProvenanceBadge } from "@/components/ui";
import { maxBand } from "@/lib/riskBand";
import { limitedFetch } from "@/lib/limitedFetch";
import EvidenceDetails from "@/components/chart/EvidenceDetails";
import ClinicalInputs from "@/components/chart/ClinicalInputs";
import CardError from "@/components/chart/CardError";
import { Loading, HisPending, AutoDetected } from "@/components/chart/CardNote";

const api = (p: string) => `/api/twin${p}`;

const BAND = (b: string): [string, string] =>
  b === "highest" || b === "high" ? ["var(--risk-high)", "var(--risk-high-bg)"]
    : b === "moderate" ? ["var(--risk-med)", "var(--risk-med-bg)"]
      : ["var(--risk-low)", "var(--risk-low-bg)"];

const LABEL: Record<string, string> = { low: "저위험", moderate: "중등도", high: "고위험", highest: "최고위험" };
const FACTOR_KO: Record<string, string> = {
  malignancy: "악성종양", prior_vte: "과거 VTE", other_thrombophilia: "혈전성향",
  chf: "심부전", copd: "COPD", lung_disease: "폐질환", acute_mi: "급성 심근경색",
  stroke: "뇌졸중", ibd: "염증성 장질환", varicose_veins: "정맥류",
};

/** 외과 VTE 위험 — Caprini RAM 2005. 나이·BMI·문제목록 자동, 수술 인자는 임상 입력. 참고용 결정지원. */
export default function CapriniRiskCard({ patientId, onBand, bandKey, preloaded }:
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
    limitedFetch(api(`/api/v1/patients/${patientId}/caprini-risk${q ? `?${q}` : ""}`))
      .then((r) => r.json()).then((j) => { setD(j?.data ?? null); setState("idle"); })
      .catch(() => setState("error"));
  }, [patientId, q, preloaded]);
  useEffect(() => { load(); }, [load]);

  const topBand = maxBand([d?.caprini?.riskBand]);
  useEffect(() => { if (topBand && onBand && bandKey) onBand(bandKey, topBand); }, [topBand, bandKey, onBand]);

  if (state === "error") return <CardError title="외과 VTE 위험(Caprini)" onRetry={load} />;
  const cp = d?.caprini;
  const [c, bg] = BAND(cp?.riskBand ?? "low");
  const detected: string[] = d?.detectedFactors ?? [];

  return (
    <Card title="외과 VTE 위험(Caprini)" tier="derived" right={<ProvenanceBadge tier="derived" />}
      disclaimer="참고용 결정지원 · 진단 아님 · 외과 예방 대상 · 수술·응고 인자는 임상 입력">
      {state === "loading" && <Loading />}
      {state === "idle" && cp && (
        <div style={{ display: "grid", gap: 8 }}>
          <div style={{ padding: "9px 12px", borderRadius: 10, background: bg, border: `1px solid ${c}` }}>
            <div style={{ display: "flex", alignItems: "baseline", gap: 8, flexWrap: "wrap" }}>
              <span style={{ font: "var(--t-body)", color: c, fontWeight: 700 }}>
                {cp.score}점 · {LABEL[cp.riskBand] ?? cp.riskBand}
              </span>
              <span style={{ font: "var(--t-cap)", color: "var(--fg-3)" }}>
                나이 {cp.agePoints} · BMI {cp.bmiPoints} · 인자 {cp.factorPoints}
              </span>
            </div>
            <div style={{ font: "var(--t-cap)", color: "var(--fg-3)", marginTop: 3 }}>{cp.recommendation}</div>
          </div>
          {detected.length > 0 && (
            <AutoDetected>{detected.map((f) => FACTOR_KO[f] ?? f).join("·")}</AutoDetected>
          )}
          {(d?.recentSurgery?.recentSurgery || d?.centralLine) && (
            <AutoDetected>
              {[
                d.recentSurgery?.recentSurgery && `최근 수술${d.recentSurgery.majorByDuration ? "(대수술·마취>45분)" : ""}`,
                d.centralLine && "중심정맥관(HAI 감시)",
              ].filter(Boolean).join(" · ")} — HIS SMART
            </AutoDetected>
          )}
          <HisPending fields="석고·응고인자" effect="임상 입력 시 점수 상향" />
          <p style={{ font: "var(--t-cap)", color: "var(--fg-3)", margin: 0 }}>
            {cp.source} · 나이·BMI·문제목록 자동
          </p>
          <ClinicalInputs appliedQuery={q} onApply={setQ} fields={[
            { name: "bmi", label: "BMI", type: "number", hint: ">25 +1" },
            { name: "minor_surgery", label: "소수술", type: "bool", csv: "factors", hint: "+1" },
            { name: "varicose_veins", label: "정맥류", type: "bool", csv: "factors", hint: "+1" },
            { name: "swollen_legs", label: "다리 부종", type: "bool", csv: "factors", hint: "+1" },
            { name: "bed_rest_medical", label: "내과 와상", type: "bool", csv: "factors", hint: "+1" },
            { name: "pregnancy_postpartum", label: "임신/산욕", type: "bool", csv: "factors", hint: "+1" },
            { name: "oral_contraceptives", label: "경구피임/호르몬", type: "bool", csv: "factors", hint: "+1" },
            { name: "arthroscopic_surgery", label: "관절경 수술", type: "bool", csv: "factors", hint: "+2" },
            { name: "laparoscopic_surgery", label: "복강경(>45분)", type: "bool", csv: "factors", hint: "+2" },
            { name: "major_open_surgery", label: "대수술(>45분)", type: "bool", csv: "factors", hint: "+2 · 자동감지 보완" },
            { name: "confined_bed_72h", label: "72h 이상 와상", type: "bool", csv: "factors", hint: "+2" },
            { name: "plaster_cast", label: "석고 고정", type: "bool", csv: "factors", hint: "+2" },
            { name: "factor_v_leiden", label: "Factor V Leiden", type: "bool", csv: "factors", hint: "+3" },
            { name: "prothrombin_20210a", label: "프로트롬빈 20210A", type: "bool", csv: "factors", hint: "+3" },
            { name: "lupus_anticoagulant", label: "루푸스 항응고인자", type: "bool", csv: "factors", hint: "+3" },
            { name: "anticardiolipin", label: "항카디오리핀 항체", type: "bool", csv: "factors", hint: "+3" },
            { name: "elevated_homocysteine", label: "호모시스테인↑", type: "bool", csv: "factors", hint: "+3" },
            { name: "hit", label: "HIT", type: "bool", csv: "factors", hint: "+3" },
            { name: "elective_arthroplasty", label: "선택적 관절치환", type: "bool", csv: "factors", hint: "+5" },
            { name: "hip_pelvis_leg_fracture", label: "고관절/골반/다리 골절", type: "bool", csv: "factors", hint: "+5" },
            { name: "multiple_trauma", label: "다발 외상", type: "bool", csv: "factors", hint: "+5" },
            { name: "spinal_cord_injury", label: "척수손상(마비)", type: "bool", csv: "factors", hint: "+5" },
          ]} />
          <EvidenceDetails keys={["caprini"]} paper="04-vte" />
        </div>
      )}
    </Card>
  );
}
