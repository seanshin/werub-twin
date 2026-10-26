"use client";

import { useCallback, useEffect, useState } from "react";
import { Card, EmptyState, Skeleton, ProvenanceBadge } from "@/components/ui";

const api = (p: string) => `/api/twin${p}`;

const CONSENT_ITEMS = [
  { label: "트윈/WeRU.B 활용", desc: "위험·서사·아바타 등 파생/WeRU.B 기능 전반" },
  { label: "활력징후", desc: "NEWS2·혈역학(twin_vitals 게이트)" },
  { label: "영상", desc: "PACS 스터디·WeRU.B 판독(twin_imaging 게이트)" },
];

export interface AuditTabProps { patientId: string }

/** 탭⑫ 동의·감사 — 동의 게이트 설명 + PHI 접근 이력(설계서 §4.12). 역할별 가시범위. */
export default function AuditTab({ patientId }: AuditTabProps) {
  const [logs, setLogs] = useState<any>(null);
  const [state, setState] = useState<"loading" | "ok" | "forbidden" | "error">("loading");

  const load = useCallback(async () => {
    setState("loading");
    try {
      const r = await fetch(api(`/api/v1/audit/logs?resource=Patient/${patientId}&limit=20`)).then((x) => x.json());
      if (r?.error) return setState(r.error.code === "FORBIDDEN" ? "forbidden" : "error");
      setLogs(r?.data || []); setState("ok");
    } catch { setState("error"); }
  }, [patientId]);

  useEffect(() => { load(); }, [load]);

  return (
    <div style={{ display: "grid", gap: 12 }}>
      <Card title="동의 상태" tier="his" right={<ProvenanceBadge tier="his" />}>
        <p style={{ font: "var(--t-cap)", color: "var(--fg-3)", margin: "0 0 10px" }}>
          동의는 기능별로 HIS가 강제합니다. 미동의 기능은 각 탭에서 "동의 필요"로 표시됩니다.
        </p>
        <div style={{ display: "grid", gap: 8 }}>
          {CONSENT_ITEMS.map((c) => (
            <div key={c.label} style={{ display: "grid", gridTemplateColumns: "120px 1fr", gap: 10, padding: "6px 0", borderBottom: "1px solid var(--border)" }}>
              <span style={{ font: "var(--t-body)", color: "var(--fg)" }}>{c.label}</span>
              <span style={{ font: "var(--t-cap)", color: "var(--fg-2)" }}>{c.desc}</span>
            </div>
          ))}
        </div>
      </Card>

      <Card title="PHI 접근 이력 (ATNA)" tier="his" right={<ProvenanceBadge tier="his" />}>
        {state === "loading" ? <Skeleton height={80} /> :
          state === "forbidden" ? <EmptyState kind="empty" title="관리자 전용" desc="환자 접근 이력은 관리자(admin) 권한에서 조회됩니다." /> :
            state === "error" ? <EmptyState kind="error" /> :
              !logs?.length ? <EmptyState kind="empty" desc="이 환자에 대한 접근 이력이 없습니다." /> : (
                <div style={{ display: "grid", gap: 0 }}>
                  <div style={{ display: "grid", gridTemplateColumns: "150px 100px 1fr 110px", gap: 8, font: "var(--t-cap)", color: "var(--fg-3)", padding: "4px 0", borderBottom: "1px solid var(--border)" }}>
                    <span>시각</span><span>행위자</span><span>엔드포인트</span><span>동작</span>
                  </div>
                  {logs.map((a: any) => (
                    <div key={a.id} className="tnum" style={{ display: "grid", gridTemplateColumns: "150px 100px 1fr 110px", gap: 8, font: "var(--t-cap)", color: "var(--fg-2)", padding: "5px 0", borderBottom: "1px solid var(--border)" }}>
                      <span>{(a.ts || "").replace("T", " ").slice(0, 19)}</span>
                      <span style={{ color: "var(--fg)" }}>{a.actor_uid}</span>
                      <span>{a.endpoint}</span>
                      <span>{a.action}</span>
                    </div>
                  ))}
                </div>
              )}
        <p style={{ font: "var(--t-cap)", color: "var(--fg-3)", margin: "10px 0 0" }}>접근 사실만 기록(누가·언제·무엇) · 임상 페이로드 미저장(비PHI).</p>
      </Card>
    </div>
  );
}
