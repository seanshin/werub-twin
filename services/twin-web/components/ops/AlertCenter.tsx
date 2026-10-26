"use client";

import { useState } from "react";
import { Card, EmptyState, ProvenanceBadge, Button, cleanText, type RiskLevel } from "@/components/ui";

const api = (p: string) => `/api/twin${p}`;
const sevLevel = (s: string): RiskLevel => s === "high" ? "high" : s === "medium" ? "med" : "low";
const SEV_ORDER = ["high", "medium", "low"];

export interface AlertCenterProps { alerts: any[]; onChanged?: () => void }

/** 알림 센터 — severity 그룹핑 + ack/resolve(설계서 §6 운영). 우선순위 최상단 티어. */
export default function AlertCenter({ alerts, onChanged }: AlertCenterProps) {
  const [busy, setBusy] = useState<string | null>(null);

  const act = async (key: string, action: "ack" | "resolve") => {
    setBusy(key + action);
    try { await fetch(api(`/api/v1/alerts/${encodeURIComponent(key)}/${action}`), { method: "POST" }); onChanged?.(); }
    finally { setBusy(null); }
  };

  const active = (alerts || []).filter((a) => a.status !== "resolved");
  if (!active.length) {
    return <Card title="알림 센터" tier="derived" right={<ProvenanceBadge tier="derived" />}>
      <EmptyState kind="empty" title="활성 알림 없음" desc="현재 처리할 알림이 없습니다." />
    </Card>;
  }

  return (
    <Card title={`알림 센터 (${active.length})`} tier="derived" right={<ProvenanceBadge tier="derived" />}>
      <div style={{ display: "grid", gap: 12 }}>
        {SEV_ORDER.map((sev) => {
          const group = active.filter((a) => a.severity === sev);
          if (!group.length) return null;
          const lvl = sevLevel(sev);
          return (
            <div key={sev} style={{ display: "grid", gap: 6 }}>
              <div data-level={lvl} style={{ font: "var(--t-cap)", color: "var(--lvl)" }}>
                {sev === "high" ? "긴급" : sev === "medium" ? "주의" : "정보"} · {group.length}건
              </div>
              {group.map((a) => (
                <div key={a.key} data-level={lvl} style={{ display: "flex", alignItems: "center", gap: 10,
                  padding: "9px 12px", borderRadius: 8, background: "var(--lvl-bg)", border: "1px solid var(--lvl-bd)" }}>
                  <span className={sev === "high" && a.status === "active" ? "tw-pulse" : ""}
                    style={{ width: 8, height: 8, borderRadius: 999, background: "var(--lvl)", flex: "none" }} />
                  <div style={{ display: "grid", gap: 1, flex: 1, minWidth: 0 }}>
                    <span style={{ font: "var(--t-body)", color: "var(--fg)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{cleanText(a.message) || a.type}</span>
                    <span style={{ font: "var(--t-cap)", color: "var(--fg-3)" }}>{a.type} · {a.target}</span>
                  </div>
                  {a.status === "acked" ? <span style={{ font: "var(--t-cap)", color: "var(--fg-3)" }}>확인됨</span> :
                    <Button variant="ghost" busy={busy === a.key + "ack"} onClick={() => act(a.key, "ack")}>확인</Button>}
                  <Button busy={busy === a.key + "resolve"} onClick={() => act(a.key, "resolve")}>해결</Button>
                </div>
              ))}
            </div>
          );
        })}
      </div>
    </Card>
  );
}
