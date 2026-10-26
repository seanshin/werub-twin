"use client";

import { useCallback, useEffect, useState } from "react";
import { Card, EmptyState, Skeleton, ProvenanceBadge, type RiskLevel } from "@/components/ui";

const api = (p: string) => `/api/twin${p}`;

const condName = (c: any) => c?.code?.text || c?.code?.coding?.[0]?.display || "(미상 진단)";
const condStatus = (c: any) => c?.clinicalStatus?.coding?.[0]?.code || c?.clinicalStatus?.text;
const condDate = (c: any) => (c?.onsetDateTime || c?.recordedDate || "").slice(0, 10);

interface DerivedProblem { name: string; evidence: string; tab: string; level: RiskLevel }

function deriveProblems(base: any): DerivedProblem[] {
  if (!base) return [];
  const out: DerivedProblem[] = [];
  if (["high", "intermediate"].includes(base.ascvdCategory)) {
    const m = base.preferredAscvdModel || "ASCVD";
    const v = base.kcvdAscvd10yrPct ?? base.preventAscvd10yrPct ?? base.ascvd10yrPct;
    out.push({ name: "ASCVD 고위험", evidence: `${m} ${v != null ? v + "%" : ""} → 위험평가`, tab: "risk", level: "high" });
  }
  if (base.ckdStage && /G[345]/.test(base.ckdStage)) {
    out.push({ name: `신기능 저하 (CKD ${base.ckdStage})`, evidence: `eGFR ${base.egfr} → 검사`, tab: "labs", level: /G[45]/.test(base.ckdStage) ? "high" : "med" });
  }
  if (base.riskLevel === "high") {
    out.push({ name: "종합위험 高", evidence: `지수 ${base.riskIndex} → 위험평가`, tab: "risk", level: "high" });
  }
  return out;
}

export interface ProblemsTabProps { patientId: string; base: any | null; onJump?: (tab: string) => void }

/** 탭② 문제목록(POMR) — HIS 진단 + 트윈 파생문제(점선 배지·근거 딥링크)(설계서 §4.2). */
export default function ProblemsTab({ patientId, base, onJump }: ProblemsTabProps) {
  const [conds, setConds] = useState<any[] | null>(null);
  const [state, setState] = useState<"loading" | "ok" | "error">("loading");

  const load = useCallback(async () => {
    setState("loading");
    try {
      const r = await fetch(api(`/api/v1/patients/${patientId}/clinical`)).then((x) => x.json());
      if (!r?.data) return setState("error");
      setConds(r.data.conditions || []); setState("ok");
    } catch { setState("error"); }
  }, [patientId]);

  useEffect(() => { load(); }, [load]);

  const derived = deriveProblems(base);

  return (
    <Card title="문제목록" tier="his" right={<ProvenanceBadge tier="his" />}>
      {state === "loading" ? <div style={{ display: "grid", gap: 8 }}>{[0, 1, 2].map((i) => <Skeleton key={i} height={22} />)}</div> :
        state === "error" ? <EmptyState kind="error" /> : (
          <div style={{ display: "grid", gap: 4 }}>
            {/* 헤더 */}
            <div style={{ display: "grid", gridTemplateColumns: "1fr 90px 90px", gap: 8, font: "var(--t-cap)", color: "var(--fg-3)", paddingBottom: 4, borderBottom: "1px solid var(--border)" }}>
              <span>문제</span><span>상태</span><span>개시일</span>
            </div>
            {/* HIS 능동 진단 */}
            {(conds || []).map((c, i) => (
              <div key={i} style={{ display: "grid", gridTemplateColumns: "1fr 90px 90px", gap: 8, padding: "7px 0", borderBottom: "1px solid var(--border)", alignItems: "center" }}>
                <span style={{ font: "var(--t-body)", color: "var(--fg)" }}>{condName(c)}</span>
                <span style={{ font: "var(--t-cap)", color: "var(--fg-2)" }}>{condStatus(c) || "—"}</span>
                <span className="tnum" style={{ font: "var(--t-cap)", color: "var(--fg-3)" }}>{condDate(c) || "—"}</span>
              </div>
            ))}
            {/* 트윈 파생문제 */}
            {derived.map((p, i) => (
              <div key={`d${i}`} data-level={p.level} onClick={() => onJump?.(p.tab)}
                style={{ display: "grid", gridTemplateColumns: "1fr 90px 90px", gap: 8, padding: "7px 8px", margin: "0 -8px",
                  border: "1px dashed var(--border-strong)", borderRadius: 8, alignItems: "center", cursor: "pointer" }}>
                <span style={{ display: "flex", alignItems: "center", gap: 6 }}>
                  <span style={{ width: 7, height: 7, borderRadius: 999, background: "var(--lvl)" }} />
                  <span style={{ font: "var(--t-body)", color: "var(--fg)" }}>{p.name}</span>
                  <ProvenanceBadge tier="derived" label="파생" />
                </span>
                <span style={{ font: "var(--t-cap)", color: "var(--link)" }}>모니터</span>
                <span style={{ font: "var(--t-cap)", color: "var(--fg-3)" }}>{p.evidence.split("→")[0]}</span>
              </div>
            ))}
            {!conds?.length && !derived.length && <EmptyState kind="empty" desc="등록된 진단이 없습니다." />}
          </div>
        )}
      <p style={{ font: "var(--t-cap)", color: "var(--fg-3)", margin: "10px 0 0" }}>◆ HIS 진단(실선) · ◇ 트윈 파생문제(점선·클릭 시 근거 탭 이동)</p>
    </Card>
  );
}
