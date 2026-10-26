"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Card, EmptyState, Skeleton, ProvenanceBadge, StatusChip, levelFromRiskLevel, type RiskLevel } from "@/components/ui";
import AlertCenter from "@/components/ops/AlertCenter";
import PulseForecastPanel from "@/components/ops/PulseForecastPanel";

const api = (p: string) => `/api/twin${p}`;
const pid = (ref?: string) => (ref || "").split("/")[1] || "";

function KpiStat({ label, value, sub, level = "none" }: { label: string; value: string; sub?: string; level?: RiskLevel }) {
  return (
    <div data-level={level} style={{ background: "var(--el)", border: "1px solid var(--border)", borderRadius: 12, padding: 14, display: "grid", gap: 3 }}>
      <span style={{ font: "var(--t-cap)", color: "var(--fg-2)" }}>{label}</span>
      <span className="tnum" style={{ font: "var(--t-h1)", color: level === "none" ? "var(--fg)" : "var(--lvl)" }}>{value}</span>
      {sub && <span className="tnum" style={{ font: "var(--t-cap)", color: "var(--fg-3)" }}>{sub}</span>}
    </div>
  );
}

const pct = (v: any) => v == null ? "—" : `${Math.round(Number(v) * 100)}%`;
const occLevel = (v: any): RiskLevel => v == null ? "none" : v >= 0.9 ? "high" : v >= 0.75 ? "med" : "low";

/** 운영 콘솔(P7) — 임상 차트와 분리된 운영 모드. 알림 우선 티어 + KPI + 코호트 + 위험보드. */
export default function OpsConsole() {
  const [d, setD] = useState<any>({});
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    const j = (p: string) => fetch(api(p)).then((x) => x.json()).catch(() => null);
    const [al, bed, icu, er, or_, dev, coh, board] = await Promise.all([
      j("/api/v1/alerts"),
      j("/api/v1/kpi/ops?metric=bed_occupancy"), j("/api/v1/kpi/ops?metric=icu_occupancy"),
      j("/api/v1/kpi/ops?metric=er_wait"), j("/api/v1/kpi/ops?metric=or_utilization"),
      j("/api/v1/kpi/devices?metric=inspection_compliance"), j("/api/v1/kpi/cohort"),
      j("/api/v1/kpi/patients?metric=risk_board"),
    ]);
    setD({ alerts: al?.data || [], bed: bed?.data, icu: icu?.data, er: er?.data, or: or_?.data,
      dev: dev?.data, coh: coh?.data, board: board?.data });
    setLoading(false);
  }, []);

  useEffect(() => { load(); }, [load]);

  const coh = d.coh, board = d.board?.board || [];

  return (
    <div className="tw-light"><main style={{ maxWidth: 1100, margin: "0 auto", padding: "24px 20px 80px", display: "grid", gap: 18 }}>
      <header style={{ display: "flex", alignItems: "baseline", gap: 12 }}>
        <h1 style={{ font: "var(--t-display)", margin: 0 }}>운영 콘솔</h1>
        <span style={{ color: "var(--fg-3)", font: "var(--t-cap)" }}>운영 모드 · 비PHI 집계</span>
        <Link href="/" style={{ marginLeft: "auto", color: "var(--link)", font: "var(--t-cap)" }}>← 기존 대시보드</Link>
      </header>

      {/* 1. 알림(최상단 티어) */}
      {loading ? <Card title="알림 센터"><Skeleton height={70} /></Card> : <AlertCenter alerts={d.alerts} onChanged={load} />}

      {/* 2. KPI 요약 */}
      <Card title="운영 지표" right={<ProvenanceBadge tier="derived" />}>
        {loading ? <Skeleton height={80} /> : (
          <div style={{ display: "grid", gap: 10, gridTemplateColumns: "repeat(auto-fit,minmax(150px,1fr))" }}>
            <KpiStat label="병상 점유율" value={pct(d.bed?.value)} sub={`${d.bed?.occupied ?? "—"}/${d.bed?.total ?? "—"}`} level={occLevel(d.bed?.value)} />
            <KpiStat label="ICU 점유율" value={pct(d.icu?.value)} sub={`${d.icu?.occupied ?? "—"}/${d.icu?.total ?? "—"}`} level={occLevel(d.icu?.value)} />
            <KpiStat label="ER 평균 대기" value={d.er?.value != null ? `${d.er.value}분` : "—"} level={d.er?.value >= 60 ? "high" : d.er?.value >= 30 ? "med" : "low"} />
            <KpiStat label="OR 가동률" value={pct(d.or?.value)} sub={`${d.or?.active ?? "—"}/${d.or?.rooms ?? "—"}실`} />
            <KpiStat label="장비 점검 준수" value={pct(d.dev?.compliance_rate)} sub={d.dev?.overdue != null ? `지연 ${d.dev.overdue}건` : undefined}
              level={d.dev?.compliance_rate != null && d.dev.compliance_rate < 0.9 ? "med" : "low"} />
          </div>
        )}
      </Card>

      {/* 2.5 Pulse 예후 What-if (SOUP-18·관리자·조언적) */}
      <PulseForecastPanel />

      {/* 3. 코호트(병동) */}
      {coh && (
        <Card title="코호트 (병동 계층)" tier="derived" right={<ProvenanceBadge tier="derived" />}
          disclaimer="병동 계층 비PHI 집계 · 환자 식별자 없음">
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 12 }}>
            <StatusChip icon="👥" label="전체" value={coh.total} level="none" />
            <StatusChip icon="🔴" label="고위험" value={coh.high} level="high" />
            <StatusChip icon="🟡" label="중위험" value={coh.medium} level="med" />
            <StatusChip icon="📊" label="평균위험" value={coh.meanRiskScore ?? "—"} level={levelFromRiskLevel(coh.meanRiskScore >= 0.6 ? "high" : coh.meanRiskScore >= 0.4 ? "medium" : "low")} />
            {coh.deteriorating != null && <StatusChip icon="↗" label="악화" value={coh.deteriorating} level="med" />}
          </div>
          <div style={{ display: "grid", gap: 4 }}>
            {(coh.byWard || []).map((w: any) => (
              <div key={w.ward} style={{ display: "grid", gridTemplateColumns: "1fr 70px 70px 80px", gap: 8, padding: "6px 0", borderBottom: "1px solid var(--border)", font: "var(--t-cap)" }}>
                <span style={{ color: "var(--fg)" }}>{w.ward}</span>
                <span className="tnum" style={{ color: "var(--risk-high)" }}>고 {w.high}</span>
                <span className="tnum" style={{ color: "var(--risk-med)" }}>중 {w.medium}</span>
                <span className="tnum" style={{ color: "var(--fg-3)" }}>{Math.round((w.highPct || 0) * 100)}%</span>
              </div>
            ))}
          </div>
        </Card>
      )}

      {/* 4. 고위험 환자 보드(심화) → 차트 딥링크 */}
      <Card title={`고위험 환자 보드 ${board.length ? `(${board.length})` : ""}`} tier="derived" right={<ProvenanceBadge tier="derived" />}>
        {loading ? <Skeleton height={60} /> : !board.length ? <EmptyState kind="empty" desc="환자 트윈이 없습니다." /> : (
          <div style={{ display: "grid", gap: 6 }}>
            {board.slice(0, 12).map((b: any, i: number) => {
              const lvl = levelFromRiskLevel(b.riskLevel);
              const id = pid(b.patientRef);
              return (
                <Link key={i} href={id ? `/patient/${id}/chart` : "#"} data-level={lvl}
                  style={{ display: "flex", alignItems: "center", gap: 10, padding: "8px 12px", borderRadius: 8,
                    background: "var(--lvl-bg)", border: "1px solid var(--lvl-bd)", textDecoration: "none", color: "var(--fg)" }}>
                  <span style={{ width: 8, height: 8, borderRadius: 999, background: "var(--lvl)" }} />
                  <span className="tnum" style={{ font: "var(--t-body)" }}>{b.patientRef}</span>
                  <span style={{ font: "var(--t-cap)", color: "var(--fg-3)" }}>{b.bedRef}</span>
                  <span className="tnum" style={{ marginLeft: "auto", font: "var(--t-cap)", color: "var(--lvl)" }}>위험 {b.riskScore}</span>
                  <span style={{ font: "var(--t-cap)", color: "var(--link)" }}>차트 →</span>
                </Link>
              );
            })}
          </div>
        )}
      </Card>
    </main></div>
  );
}
