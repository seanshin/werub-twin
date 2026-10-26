import { Card, ProvenanceBadge, levelFromRiskLevel, cleanText, type RiskLevel } from "@/components/ui";

interface Action { label: string; detail: string; tab: string; level: RiskLevel }

const ORDER: Record<RiskLevel, number> = { high: 0, med: 1, low: 2, none: 3 };

function buildActions(overview: any, news2: any, base: any): Action[] {
  const acts: Action[] = [];
  const n2 = news2?.status === "ok" ? news2?.news2?.total : null;
  if (n2 != null && n2 >= 7) acts.push({ label: "긴급 평가", detail: `NEWS2 ${n2} 高 · 응급 평가·신속대응팀 고려`, tab: "vitals", level: "high" });
  else if (n2 != null && n2 >= 5) acts.push({ label: "활력 검토", detail: `NEWS2 ${n2} · 1시간마다 관찰·담당의 검토`, tab: "vitals", level: "med" });

  if (levelFromRiskLevel((overview?.patientTwin || {}).riskLevel) === "high")
    acts.push({ label: "위험 검토", detail: "종합위험 高 · 위험평가·관리 검토", tab: "risk", level: "high" });

  const cat = base?.ascvdCategory;
  if (cat === "high" || cat === "intermediate")
    acts.push({ label: "지질 관리", detail: `ASCVD ${cat === "high" ? "고위험" : "중등도"} · 스타틴·LDL 관리 검토`, tab: "risk", level: "med" });

  const st = (base?.ckdStage || "").toUpperCase();
  if (/G[45]/.test(st)) acts.push({ label: "신장내과 의뢰", detail: `CKD ${base.ckdStage} · 신장내과 의뢰·신독성 약물 주의`, tab: "labs", level: "high" });
  else if (/G3/.test(st)) acts.push({ label: "신기능 주의", detail: `CKD ${base.ckdStage} · 신독성 약물·조영제 주의·의뢰 고려`, tab: "labs", level: "med" });

  if ((base?.inputs?.hba1c ?? 0) >= 8) acts.push({ label: "혈당 관리", detail: `HbA1c ${base.inputs.hba1c}% · 혈당 강화·합병증 선별`, tab: "labs", level: "med" });

  return acts.sort((a, b) => ORDER[a.level] - ORDER[b.level]).slice(0, 6);
}

export interface InsightRailProps {
  overview: any | null;
  news2: any | null;
  risk: any | null;
  onJump?: (tab: string) => void;
}

/** 우측 인사이트 레일(§3.2) — 규칙기반 임상 요약 + 우선순위 추천 액션(파생·임상 보조). */
export default function InsightRail({ overview, news2, risk, onJump }: InsightRailProps) {
  const base = risk?.base || overview?.riskProjection || {};
  const tw = overview?.patientTwin || {};
  const alerts: any[] = overview?.alerts || [];
  const n2 = news2?.status === "ok" ? news2?.news2?.total : null;
  const rl = levelFromRiskLevel(tw.riskLevel);
  const actions = buildActions(overview, news2, base);

  const chips: { k: string; v: string; level: RiskLevel }[] = [];
  if (tw.riskLevel) chips.push({ k: "종합위험", v: `${tw.riskScore ?? "—"} ${rl === "high" ? "高" : rl === "med" ? "中" : "低"}`, level: rl });
  if (n2 != null) chips.push({ k: "NEWS2", v: String(n2), level: n2 >= 7 ? "high" : n2 >= 5 ? "med" : "low" });
  if (base.egfr != null) chips.push({ k: "eGFR", v: `${base.egfr}${base.ckdStage ? ` ${base.ckdStage}` : ""}`, level: /G[45]/.test(base.ckdStage || "") ? "high" : /G3/.test(base.ckdStage || "") ? "med" : "low" });

  return (
    <>
      <Card title="임상 인사이트" tier="derived" right={<ProvenanceBadge tier="derived" />}>
        <div style={{ display: "grid", gap: 6 }}>
          {chips.length ? chips.map((c) => (
            <div key={c.k} data-level={c.level} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", font: "var(--t-cap)" }}>
              <span style={{ color: "var(--fg-2)" }}>{c.k}</span>
              <span className="tnum" style={{ color: c.level === "low" ? "var(--fg)" : "var(--lvl)", fontWeight: 600 }}>{c.v}</span>
            </div>
          )) : <span style={{ font: "var(--t-cap)", color: "var(--fg-3)" }}>지표 산출 대기</span>}
        </div>
        <p style={{ font: "var(--t-cap)", color: "var(--fg-3)", margin: "10px 0 0" }}>규칙기반 파생 · 임상 판단 보조</p>
      </Card>

      <Card title="추천 액션" tier="derived" right={<ProvenanceBadge tier="derived" />}>
        {!actions.length ? (
          <p style={{ font: "var(--t-cap)", color: "var(--fg-3)", margin: 0 }}>현재 권고된 즉각 조치 없음.</p>
        ) : (
          <div style={{ display: "grid", gap: 8 }}>
            {actions.map((a, i) => (
              <button key={i} data-level={a.level} onClick={() => onJump?.(a.tab)}
                style={{ textAlign: "left", display: "grid", gap: 2, padding: "9px 11px", borderRadius: 10,
                  background: "var(--lvl-bg)", border: "1px solid var(--lvl-bd)", cursor: "pointer" }}>
                <span style={{ display: "flex", alignItems: "center", gap: 6, font: "var(--t-body)", fontWeight: 600, color: "var(--fg)" }}>
                  <span style={{ width: 7, height: 7, borderRadius: 999, background: "var(--lvl)", flex: "none" }} />
                  {a.label} <span style={{ marginLeft: "auto", font: "var(--t-cap)", color: "var(--link)" }}>→</span>
                </span>
                <span style={{ font: "var(--t-cap)", color: "var(--fg-2)" }}>{a.detail}</span>
              </button>
            ))}
          </div>
        )}
      </Card>

      {alerts.length > 0 && (
        <Card title={`활성 알림 (${alerts.length})`} tier="derived">
          <div style={{ display: "grid", gap: 6 }}>
            {alerts.slice(0, 3).map((a, i) => {
              const lvl: RiskLevel = a.severity === "high" ? "high" : a.severity === "medium" ? "med" : "low";
              return (
                <div key={i} data-level={lvl} style={{ font: "var(--t-cap)", color: "var(--lvl)", display: "flex", gap: 6 }}>
                  <span aria-hidden>●</span><span style={{ color: "var(--fg)" }}>{cleanText(a.message) || a.type}</span>
                </div>
              );
            })}
          </div>
        </Card>
      )}
    </>
  );
}
