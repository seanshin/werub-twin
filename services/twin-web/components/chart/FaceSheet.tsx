import { StatusChip, Skeleton, levelFromRiskLevel, levelFromScore, isUuidLike, type RiskLevel } from "@/components/ui";

export interface FaceSheetProps {
  overview: any | null;
  news2: any | null;
  loading?: boolean;
  /** 칩 클릭 → 탭 점프 */
  onJump?: (tab: string) => void;
}

function ckdLevel(stage?: string | null): RiskLevel {
  const s = (stage || "").toUpperCase();
  if (/G[45]/.test(s)) return "high";
  if (/G3/.test(s)) return "med";
  if (/G[12]/.test(s)) return "low";
  return "none";
}

/**
 * 차트 표지(Face Sheet) — 항상 상단 고정. 3초 환자 파악(설계서 §4.1/§8.1).
 * PHI(성명·MRN)는 표지에만. 핵심칩은 비정상만 채색·클릭→탭 점프.
 */
export default function FaceSheet({ overview, news2, loading, onJump }: FaceSheetProps) {
  const d = overview?.demographics || {};
  const bed = overview?.bed || null;
  const risk = overview?.riskProjection || {};
  const tw = overview?.patientTwin || {};
  const alerts: any[] = overview?.alerts || [];
  const meds = overview?.clinical?.medications;

  const sex = d.sex === "male" ? "M" : d.sex === "female" ? "F" : (d.sex || "—");
  // 표지 "위험" = 트윈 운영 위험(riskScore/riskLevel) — 알림·워크리스트·보드와 동일 기준.
  // (riskProjection.riskIndex는 임상 종합지수·참고용 → 위험평가 탭에서만 노출)
  const riskLevel = levelFromRiskLevel(tw.riskLevel) !== "none"
    ? levelFromRiskLevel(tw.riskLevel)
    : levelFromScore(tw.riskScore);
  const riskValue = tw.riskScore != null ? tw.riskScore : (risk.riskIndex ?? "—");
  // 병상 라벨: room/bed(예: 302-B) 우선, ward가 UUID면 숨김
  const bedLabel = bed
    ? ([bed.room && `${bed.room}호`, bed.bed].filter(Boolean).join(" ")
        || (!isUuidLike(bed.ward) ? bed.ward : ""))
    : "";
  const news2Total = news2?.status === "ok" ? news2?.news2?.total : null;
  const news2Level: RiskLevel = news2Total == null ? "none" : news2Total >= 7 ? "high" : news2Total >= 5 ? "med" : "low";

  return (
    <header
      style={{
        background: "linear-gradient(180deg, var(--bg-elev), color-mix(in srgb, var(--bg-elev) 88%, transparent))",
        backdropFilter: "blur(8px)", WebkitBackdropFilter: "blur(8px)",
        borderBottom: "1px solid var(--border)", padding: "14px 0",
      }}
    >
     <div style={{ maxWidth: 1100, margin: "0 auto", padding: "0 20px", display: "grid", gap: 10 }}>
      <div style={{ display: "flex", alignItems: "baseline", gap: 14, flexWrap: "wrap" }}>
        {loading ? (
          <Skeleton width={220} height={26} />
        ) : (
          <>
            <span style={{ font: "var(--t-display)", fontSize: 24 }}>{d.name || "환자"}</span>
            <span className="tnum" style={{ color: "var(--fg-2)", font: "var(--t-h2)" }}>{d.age ?? "—"}/{sex}</span>
            <span className="tnum" style={{ color: "var(--fg-3)", font: "var(--t-cap)", userSelect: "all" }}>
              MRN {overview?.mrn || "—"}
            </span>
            {bed && (bedLabel || bed.status) && (
              <span style={{ color: "var(--fg-2)", font: "var(--t-cap)" }}>
                🛏 {bedLabel || "병상"}{bed.status ? ` · ${bed.status}` : ""}
              </span>
            )}
          </>
        )}
      </div>

      <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
        {loading ? (
          <>
            <Skeleton width={120} height={32} radius={8} />
            <Skeleton width={96} height={32} radius={8} />
            <Skeleton width={96} height={32} radius={8} />
          </>
        ) : (
          <>
            <StatusChip icon="🫀" label="NEWS2" value={news2Total ?? "—"} level={news2Level} showLevelTag
              onClick={() => onJump?.("vitals")} />
            <StatusChip icon="📈" label="위험" value={riskValue} level={riskLevel} showLevelTag
              onClick={() => onJump?.("risk")} />
            <StatusChip icon="🩸" label="eGFR" value={risk.egfr ?? "—"} level={ckdLevel(risk.ckdStage)}
              tag={risk.ckdStage || undefined} onClick={() => onJump?.("labs")} />
            {meds != null && (
              <StatusChip icon="💊" label="투약" value={`${meds}제`} level="none" onClick={() => onJump?.("meds")} />
            )}
            {alerts.length > 0 && (
              <StatusChip icon="⚠" label="알림" value={alerts.length} level="high" onClick={() => onJump?.("summary")} />
            )}
          </>
        )}
      </div>
     </div>
    </header>
  );
}
