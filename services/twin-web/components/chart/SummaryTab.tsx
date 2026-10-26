import { Card, EmptyState, StatusChip, ProvenanceBadge, levelFromRiskLevel, levelFromScore, cleanText, type RiskLevel } from "@/components/ui";

export interface SummaryTabProps {
  overview: any | null;
  news2: any | null;
  risk: any | null;
  onJump?: (tab: string) => void;
}

/** 탭① 요약 — 활성 알림 + 핵심 위험 + 빠른 이동(설계서 §3.2). 이미 로드된 데이터 재사용. */
export default function SummaryTab({ overview, news2, risk, onJump }: SummaryTabProps) {
  const base = risk?.base || overview?.riskProjection || {};
  const tw = overview?.patientTwin || {};
  const alerts: any[] = overview?.alerts || [];
  const clin = overview?.clinical || {};
  const n2 = news2?.status === "ok" ? news2?.news2?.total : null;
  const n2Level: RiskLevel = n2 == null ? "none" : n2 >= 7 ? "high" : n2 >= 5 ? "med" : "low";
  // 운영 위험(트윈) — 알림/보드와 동일 기준
  const riskLevel = levelFromRiskLevel(tw.riskLevel) !== "none" ? levelFromRiskLevel(tw.riskLevel) : levelFromScore(tw.riskScore);
  const riskValue = tw.riskScore != null ? tw.riskScore : (base.riskIndex ?? "—");

  return (
    <div style={{ display: "grid", gap: 12 }}>
      <Card title="활성 알림" tier="derived" right={<ProvenanceBadge tier="derived" />}>
        {!alerts.length ? <EmptyState kind="empty" title="활성 알림 없음" desc="현재 이 환자에 대한 활성 알림이 없습니다." /> : (
          <div style={{ display: "grid", gap: 8 }}>
            {alerts.map((a, i) => {
              const lvl: RiskLevel = a.severity === "high" ? "high" : a.severity === "medium" ? "med" : "low";
              return (
                <div key={i} data-level={lvl} style={{ display: "flex", alignItems: "center", gap: 10, padding: "8px 12px", borderRadius: 8, background: "var(--lvl-bg)", border: "1px solid var(--lvl-bd)" }}>
                  <span style={{ width: 8, height: 8, borderRadius: 999, background: "var(--lvl)" }} />
                  <span style={{ font: "var(--t-body)", color: "var(--fg)" }}>{cleanText(a.message) || a.type}</span>
                  <span style={{ marginLeft: "auto", font: "var(--t-cap)", color: "var(--fg-3)" }}>{a.severity}</span>
                </div>
              );
            })}
          </div>
        )}
      </Card>

      <Card title="핵심 지표" right={<ProvenanceBadge tier="derived" />}>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
          <StatusChip icon="🫀" label="NEWS2" value={n2 ?? "—"} level={n2Level} showLevelTag onClick={() => onJump?.("vitals")} />
          <StatusChip icon="📈" label="위험" value={riskValue} level={riskLevel} showLevelTag onClick={() => onJump?.("risk")} />
          <StatusChip icon="🩸" label="eGFR" value={base.egfr ?? "—"} tag={base.ckdStage || undefined}
            level={base.ckdStage && /G[45]/.test(base.ckdStage) ? "high" : base.ckdStage && /G3/.test(base.ckdStage) ? "med" : "low"}
            onClick={() => onJump?.("labs")} />
        </div>
      </Card>

      <Card title="빠른 이동">
        <div style={{ display: "grid", gap: 8, gridTemplateColumns: "repeat(auto-fit,minmax(150px,1fr))" }}>
          {[
            { t: "problems", l: "문제목록", v: undefined },
            { t: "labs", l: "검사", v: undefined },
            { t: "meds", l: "투약", v: clin.medications != null ? `${clin.medications}제` : undefined },
            { t: "imaging", l: "영상", v: overview?.imaging?.count != null ? `${overview.imaging.count}건` : undefined },
            { t: "cds", l: "의사결정지원", v: undefined },
            { t: "handoff", l: "인계", v: undefined },
          ].map((x) => (
            <button key={x.t} className="tw-btn" style={{ justifyContent: "space-between", display: "flex" }} onClick={() => onJump?.(x.t)}>
              {x.l}{x.v && <span style={{ color: "var(--fg-3)", font: "var(--t-cap)" }}>{x.v}</span>}
            </button>
          ))}
        </div>
      </Card>
    </div>
  );
}
