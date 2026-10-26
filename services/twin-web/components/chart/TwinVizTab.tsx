"use client";

import { useCallback, useEffect, useState } from "react";
import { Card, EmptyState, Skeleton, ProvenanceBadge, levelFromRiskLevel, type RiskLevel } from "@/components/ui";
import PatientAvatar from "@/components/PatientAvatar";
import ConnectedSystems from "@/components/chart/ConnectedSystems";
import { limitedFetch } from "@/lib/limitedFetch";

const api = (p: string) => `/api/twin${p}`;

function OrganCard({ name, icon, level, metric, alert }: { name: string; icon: string; level: RiskLevel; metric: string; alert?: boolean }) {
  return (
    <div data-level={level} style={{ border: "1px solid var(--lvl-bd)", background: "var(--lvl-bg)", borderRadius: 12, padding: 14, display: "grid", gap: 4 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
        <span style={{ fontSize: 18 }} aria-hidden>{icon}</span>
        <span style={{ font: "var(--t-h2)" }}>{name}</span>
        {alert && <span className="tw-pulse" style={{ marginLeft: "auto", width: 8, height: 8, borderRadius: 999, background: "var(--risk-high)" }} />}
      </div>
      <span className="tnum" style={{ font: "var(--t-body)", color: "var(--lvl)" }}>{metric}</span>
    </div>
  );
}

export interface TwinVizTabProps { patientId: string }

/** 탭⑨ 트윈 시각화(보조) — 장기 텍스트 대시보드(우선) + 3D 아바타(설계서 §4.9). */
export default function TwinVizTab({ patientId }: TwinVizTabProps) {
  const [d, setD] = useState<any>(null);
  const [state, setState] = useState<"loading" | "ok" | "gate" | "error">("loading");

  const load = useCallback(async () => {
    setState("loading");
    try {
      const r = await limitedFetch(api(`/api/v1/patients/${patientId}/avatar?vitals=true`)).then((x) => x.json());
      const data = r?.data;
      if (!data) return setState("error");
      if (data.status === "consent_required") return setState("gate");
      setD(data); setState("ok");
    } catch { setState("error"); }
  }, [patientId]);

  useEffect(() => { load(); }, [load]);

  if (state === "loading") return <Card title="트윈 시각화"><Skeleton height={120} /></Card>;
  if (state === "gate") return <Card title="트윈 시각화"><EmptyState kind="gate" /></Card>;
  if (state === "error" || !d?.organs) return <Card title="트윈 시각화"><EmptyState kind="error" action={undefined} /></Card>;

  const o = d.organs;
  const lv = (s?: string) => levelFromRiskLevel(s);

  return (
    <div style={{ display: "grid", gap: 12 }}>
      <Card title="장기 상태 (대시보드)" tier="derived" right={<ProvenanceBadge tier="derived" />}
        disclaimer="0D/WeRU.B 유래 시각화 · 임상 판단을 대체하지 않습니다.">
        <div style={{ display: "grid", gap: 10, gridTemplateColumns: "repeat(auto-fit,minmax(180px,1fr))" }}>
          <OrganCard name="심장" icon="🫀" level={lv(o.heart?.risk)} alert={o.heart?.alert}
            metric={o.heart?.ascvd10yrPct != null ? `ASCVD ${o.heart.ascvd10yrPct}%` : o.heart?.beatBpm != null ? `${o.heart.beatBpm} bpm` : "—"} />
          <OrganCard name="폐" icon="🫁" level={lv(o.lungs?.risk)} alert={o.lungs?.alert}
            metric={o.lungs?.spo2 != null ? `SpO₂ ${o.lungs.spo2}% · RR ${o.lungs?.rr ?? "—"}` : "—"} />
          <OrganCard name="신장" icon="🫘" level={lv(o.kidney?.risk)} alert={o.kidney?.alert}
            metric={o.kidney?.egfr != null ? `eGFR ${o.kidney.egfr}${o.kidney?.ckdStage ? ` · ${o.kidney.ckdStage}` : ""}` : "—"} />
        </div>
        {d.overlays?.imagingCount != null && (
          <p style={{ font: "var(--t-cap)", color: "var(--fg-3)", margin: "10px 0 0" }}>영상 {d.overlays.imagingCount}건 연동</p>
        )}
      </Card>

      <ConnectedSystems data={d} />

      <div className="tw-3d-optional">
        <Card title="3D 아바타" tier="derived"
          disclaimer="보조 시각화 · 데스크톱 권장 · 임상 판단 대체 아님">
          <PatientAvatar data={d} height={320} />
        </Card>
      </div>
    </div>
  );
}
