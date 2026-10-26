"use client";

import { useCallback, useEffect, useState } from "react";
import { Card, EmptyState, Skeleton, ProvenanceBadge, Button, ReferenceTable, type RefBand } from "@/components/ui";

// DUR 점검 유형(식약처) — 설명 자료
const DUR_TYPES: RefBand[] = [
  { key: "병용금기", desc: "함께 사용 금지(중대 상호작용) — 처방 변경 필요", level: "high" },
  { key: "연령금기", desc: "특정 연령대 사용 금지 — 대체 약물 고려", level: "high" },
  { key: "노인주의", desc: "65세+ 주의(낙상·인지·신기능) — 위험-이익 재평가", level: "med" },
  { key: "중복요법", desc: "동일 효능군 중복 — 중복 제거 검토", level: "med" },
  { key: "용량주의", desc: "1일 최대 용량·투여기간 초과 주의", level: "med" },
];

const api = (p: string) => `/api/twin${p}`;

/** AI/DUR 항목(문자열 또는 객체)을 안전하게 텍스트화. */
function itemText(x: any): { main: string; sub?: string } {
  if (x == null) return { main: "—" };
  if (typeof x === "string") return { main: x };
  const drugs = [x.drug_a ?? x.drug1 ?? x.drug, x.drug_b ?? x.drug2].filter(Boolean).join(" + ");
  const desc = x.description ?? x.effect ?? x.clinical_effect ?? x.reason ?? x.note ?? x.message;
  const sev = x.severity ? `[${x.severity}] ` : "";
  return { main: drugs || x.name || sev + (desc ?? JSON.stringify(x)).slice(0, 80), sub: drugs ? sev + (desc ?? "") : undefined };
}

function AlertList({ items, level }: { items: any[]; level: "high" | "med" }) {
  if (!items?.length) return null;
  return (
    <div data-level={level} style={{ display: "grid", gap: 6 }}>
      {items.map((it, i) => {
        const t = itemText(it);
        return (
          <div key={i} style={{ display: "grid", gap: 2, padding: "8px 10px", borderRadius: 8,
            background: "var(--lvl-bg)", border: "1px solid var(--lvl-bd)" }}>
            <span style={{ font: "var(--t-body)", color: "var(--fg)" }}>{level === "high" ? "⛔ " : "⚠ "}{t.main}</span>
            {t.sub && <span style={{ font: "var(--t-cap)", color: "var(--fg-2)" }}>{t.sub}</span>}
          </div>
        );
      })}
    </div>
  );
}

export interface MedsTabProps { patientId: string }

/** 탭⑥ 투약·약물안전 — 투약목록 + 상호작용 + 식약처 DUR(금기/주의/중복)(설계서 §4.6). */
export default function MedsTab({ patientId }: MedsTabProps) {
  const [d, setD] = useState<any>(null);
  const [state, setState] = useState<"loading" | "ok" | "error">("loading");

  const load = useCallback(async () => {
    setState("loading");
    try {
      const r = await fetch(api(`/api/v1/patients/${patientId}/drug-check`)).then((x) => x.json());
      if (!r?.data) return setState("error");
      setD(r.data); setState("ok");
    } catch { setState("error"); }
  }, [patientId]);

  useEffect(() => { load(); }, [load]);

  if (state === "loading") return <Card title="투약·약물안전"><div style={{ display: "grid", gap: 8 }}>{[0, 1, 2].map((i) => <Skeleton key={i} height={24} />)}</div></Card>;
  if (state === "error") return <Card title="투약·약물안전"><EmptyState kind="error" action={<Button onClick={load}>재시도</Button>} /></Card>;

  const meds: string[] = d.medications || [];
  if (!meds.length) return <Card title="투약·약물안전"><EmptyState kind="empty" desc="HIS에 등록된 투약 기록이 없습니다." /></Card>;

  const dur = d.dur || {};
  const ints: any[] = d.interactions || [];
  const contra = dur.contraindications || [];
  const warnings = [...(dur.elderly_warnings || []), ...(dur.age_warnings || []), ...(dur.duplicate_therapy || [])];
  const clean = !contra.length && !warnings.length && !ints.length && d.result !== null;

  return (
    <div style={{ display: "grid", gap: 12 }}>
      <Card title={`투약 기록 (${meds.length}제)`} tier="his" right={<ProvenanceBadge tier="his" />}>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
          {meds.map((m, i) => (
            <span key={i} style={{ font: "var(--t-cap)", color: "var(--fg)", padding: "4px 10px",
              borderRadius: 999, background: "var(--el)", border: "1px solid var(--border)" }}>{m}</span>
          ))}
        </div>
        {d.result === null && d.note && <p style={{ font: "var(--t-cap)", color: "var(--fg-3)", margin: "10px 0 0" }}>{d.note}</p>}
      </Card>

      {d.result !== null && (
        <Card title="약물안전 점검" tier="ai" right={<ProvenanceBadge tier="ai" />}
          disclaimer={dur.disclaimer || d.disclaimer || "WeRU.B + 식약처 DUR 정본 · 처방 판단을 대체하지 않습니다."}>
          {clean ? (
            <EmptyState kind="empty" title="특이사항 없음" desc="금기·주의·주요 상호작용이 확인되지 않았습니다." />
          ) : (
            <div style={{ display: "grid", gap: 12 }}>
              {contra.length > 0 && (
                <div style={{ display: "grid", gap: 6 }}>
                  <div style={{ font: "var(--t-cap)", color: "var(--risk-high)" }}>금기 (DUR)</div>
                  <AlertList items={contra} level="high" />
                </div>
              )}
              {warnings.length > 0 && (
                <div style={{ display: "grid", gap: 6 }}>
                  <div style={{ font: "var(--t-cap)", color: "var(--warn)" }}>주의 (노인·연령·중복요법)</div>
                  <AlertList items={warnings} level="med" />
                </div>
              )}
              {ints.length > 0 && (
                <div style={{ display: "grid", gap: 6 }}>
                  <div style={{ font: "var(--t-cap)", color: d.hasMajor ? "var(--risk-high)" : "var(--warn)" }}>
                    상호작용 {d.interactionCount ?? ints.length}건{d.hasMajor ? " · major 포함" : ""}
                  </div>
                  <AlertList items={ints} level={d.hasMajor ? "high" : "med"} />
                </div>
              )}
            </div>
          )}
          <ReferenceTable
            caption="DUR 점검 유형 (식약처)"
            bands={DUR_TYPES}
            source="식약처 의약품안전사용서비스(DUR) 정본 + WeRU.B 상호작용 · 처방 판단 대체 아님"
          />
        </Card>
      )}
    </div>
  );
}
