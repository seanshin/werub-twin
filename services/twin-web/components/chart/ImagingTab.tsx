"use client";

import { useCallback, useEffect, useState } from "react";
import { Card, EmptyState, Skeleton, ProvenanceBadge, Button } from "@/components/ui";

const api = (p: string) => `/api/twin${p}`;
const uidOf = (s: any) => s?.studyUid || s?.studyUID || s?.id;

function ReportSection({ label, text }: { label: string; text?: string }) {
  if (!text) return null;
  return (
    <div style={{ display: "grid", gap: 2, marginBottom: 8 }}>
      <span style={{ font: "var(--t-cap)", color: "var(--ai)", fontWeight: 600 }}>{label}</span>
      <span style={{ font: "var(--t-body)", color: "var(--fg)", whiteSpace: "pre-wrap" }}>{text}</span>
    </div>
  );
}

export interface ImagingTabProps { patientId: string }

/** 탭⑦ 영상 — 환자 스터디 목록 + 인라인 AI 판독(소견/판독/권고)(설계서 §4.7). */
export default function ImagingTab({ patientId }: ImagingTabProps) {
  const [d, setD] = useState<any>(null);
  const [state, setState] = useState<"loading" | "ok" | "gate" | "empty" | "error">("loading");
  const [reports, setReports] = useState<Record<string, any>>({});
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(async () => {
    setState("loading");
    try {
      const r = await fetch(api(`/api/v1/imaging/patient/${patientId}`)).then((x) => x.json());
      const data = r?.data;
      if (!data) return setState("error");
      if (data.status === "consent_required") return setState("gate");
      if (!data.studies?.length) { setD(data); return setState("empty"); }
      setD(data); setState("ok");
    } catch { setState("error"); }
  }, [patientId]);

  useEffect(() => { load(); }, [load]);

  const analyze = useCallback(async (s: any) => {
    const uid = uidOf(s);
    setBusy(uid);
    try {
      const r = await fetch(api("/api/v1/imaging/analyze"), {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ study_uid: uid, modality: s.modality || "" }),
      }).then((x) => x.json());
      setReports((m) => ({ ...m, [uid]: r?.data || { error: r?.error?.message || "판독 실패" } }));
    } catch { setReports((m) => ({ ...m, [uid]: { error: "판독 실패" } })); }
    finally { setBusy(null); }
  }, []);

  if (state === "loading") return <Card title="영상검사"><div style={{ display: "grid", gap: 8 }}>{[0, 1].map((i) => <Skeleton key={i} height={56} />)}</div></Card>;
  if (state === "gate") return <Card title="영상검사"><EmptyState kind="gate" action={<Button variant="ghost" onClick={load}>다시 확인</Button>} /></Card>;
  if (state === "error") return <Card title="영상검사"><EmptyState kind="error" action={<Button onClick={load}>재시도</Button>} /></Card>;
  if (state === "empty") return <Card title="영상검사"><EmptyState kind="empty" desc="환자 MRN과 매칭되는 PACS 스터디가 없습니다(데모 PACS는 매칭 0 가능)." /></Card>;

  const studies: any[] = d.studies || [];

  return (
    <Card title={`영상검사 (${d.count ?? studies.length})`} tier="his" right={<ProvenanceBadge tier="his" />}>
      <div style={{ display: "grid", gap: 10 }}>
        {studies.map((s, i) => {
          const uid = uidOf(s);
          const rep = reports[uid];
          return (
            <div key={uid || i} style={{ border: "1px solid var(--border)", borderRadius: 12, padding: 12, background: "var(--el)", display: "flex", gap: 12 }}>
              {uid && (
                <img src={api(`/api/v1/imaging/preview?study_uid=${encodeURIComponent(uid)}`)} alt="영상 미리보기"
                  loading="lazy" onError={(e) => { (e.currentTarget as HTMLImageElement).style.display = "none"; }}
                  style={{ width: 72, height: 72, objectFit: "cover", borderRadius: 8, background: "var(--card-2)", border: "1px solid var(--border)", flex: "none" }} />
              )}
              <div style={{ flex: 1, minWidth: 0 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
                <span style={{ font: "600 12px var(--font)", padding: "2px 8px", borderRadius: 6, background: "var(--card-2)", color: "var(--link)" }}>
                  {s.modality || "—"}
                </span>
                <span style={{ font: "var(--t-cap)", color: "var(--fg-2)" }}>{s.studyDate || s.date || "—"}</span>
                <span style={{ font: "var(--t-body)", color: "var(--fg)" }}>{s.description || "(설명 없음)"}</span>
                {s.instances != null && <span style={{ font: "var(--t-cap)", color: "var(--fg-3)" }}>· {s.instances}컷</span>}
                <span style={{ flex: 1 }} />
                <Button variant="ghost" busy={busy === uid} onClick={() => analyze(s)} disabled={!uid}>AI 판독</Button>
              </div>
              {rep && (
                <div style={{ marginTop: 10, paddingTop: 10, borderTop: "1px solid var(--border)", borderLeft: "3px solid var(--ai-bd)", paddingLeft: 12 }}>
                  {rep.error ? (
                    <span style={{ font: "var(--t-cap)", color: "var(--err)" }}>⚠ {rep.error}</span>
                  ) : (
                    <>
                      <div style={{ marginBottom: 8 }}><ProvenanceBadge tier="ai" label={`WeRU.B 판독 · ${rep.model || "MedGemma"}`} /></div>
                      <ReportSection label="소견 (Findings)" text={rep.findings} />
                      <ReportSection label="판독 (Impression)" text={rep.impression} />
                      <ReportSection label="권고 (Recommendations)" text={rep.recommendations} />
                      <p style={{ font: "var(--t-cap)", color: "var(--fg-3)", margin: "6px 0 0" }}>{rep.disclaimer || "WeRU.B 참고용 · 영상의학과 전문의 최종 판독"}</p>
                    </>
                  )}
                </div>
              )}
              </div>
            </div>
          );
        })}
      </div>
    </Card>
  );
}
