import { type CSSProperties, type MouseEvent, useCallback, useEffect, useState } from "react";
import {
  Card, RiskGauge, ProvenanceBadge, EmptyState, Skeleton, Button, ReferenceTable,
  type RefBand, type RiskLevel,
} from "@/components/ui";
import { type Level, levelColor, maxBand, toLevel } from "@/lib/riskBand";
import { limitedFetch } from "@/lib/limitedFetch";
import AfibRiskCard from "@/components/chart/AfibRiskCard";
import InpatientRiskCard from "@/components/chart/InpatientRiskCard";
import GiBleedCard from "@/components/chart/GiBleedCard";
import PancreatitisCard from "@/components/chart/PancreatitisCard";
import LiverRiskCard from "@/components/chart/LiverRiskCard";
import PneumoniaRiskCard from "@/components/chart/PneumoniaRiskCard";
import PeRiskCard from "@/components/chart/PeRiskCard";
import PeSeverityCard from "@/components/chart/PeSeverityCard";
import DvtRiskCard from "@/components/chart/DvtRiskCard";
import CapriniRiskCard from "@/components/chart/CapriniRiskCard";
import EvidenceDetails from "@/components/chart/EvidenceDetails";

// 표시 모델명 → 근거 카탈로그 키(riskEvidence.ts).
const MODEL_EV_KEY: Record<string, string> = {
  "K-CVD": "kcvd", "PREVENT": "prevent", "PCE": "pce", "SCORE2-AP": "score2ap", "UKPDS": "ukpds",
};

// ASCVD 10년 위험 범주 → 관리(ACC/AHA 참고) — 설명 자료
const ASCVD_BANDS: RefBand[] = [
  { key: "low", range: "<5%", desc: "저위험", level: "low", mgmt: "생활습관 관리(금연·식이·운동) 중심. 스타틴은 일반적으로 불필요." },
  { key: "borderline", range: "5–7.5%", desc: "경계", level: "med", mgmt: "위험증강인자(가족력·CRP·관상동맥칼슘 등) 평가 후 중강도 스타틴 선택적 고려." },
  { key: "intermediate", range: "7.5–20%", desc: "중등도", level: "med", mgmt: "위험-이익 상담 후 중강도 스타틴 권고. LDL 관리 목표 설정." },
  { key: "high", range: "≥20%", desc: "고위험", level: "high", mgmt: "고강도 스타틴 권고. LDL 적극 관리·동반 위험인자 통합 관리." },
];

const FACTOR_KO: Record<string, string> = {
  hba1c: "당화혈색소", sbp: "수축기혈압", ldl: "LDL", egfr: "신기능(eGFR)", smoker: "흡연", age: "연령",
};

const CAT_KO: Record<string, { ko: string; level: RiskLevel }> = {
  high: { ko: "고위험", level: "high" },
  intermediate: { ko: "중등도", level: "med" },
  borderline: { ko: "경계", level: "med" },
  low: { ko: "저위험", level: "low" },
};

// KDIGO CKD 위험범주(eGFR×알부민뇨) → 한글·레벨
const KDIGO_KO: Record<string, { ko: string; level: RiskLevel }> = {
  "low": { ko: "저위험", level: "low" },
  "moderate": { ko: "중등도", level: "med" },
  "high": { ko: "고위험", level: "high" },
  "very-high": { ko: "초고위험", level: "high" },
};

function preferredValue(base: any): { model: string; pct: number | null } {
  const m = base?.preferredAscvdModel || "PCE";
  const pick = m === "K-CVD" ? base?.kcvdAscvd10yrPct
    : m === "PREVENT" ? base?.preventAscvd10yrPct
    : base?.ascvd10yrPct;
  return { model: m, pct: pick ?? null };
}

function ContributorBars({ contributors }: { contributors: [string, number][] }) {
  const list = (contributors || []).filter(([, v]) => v > 0);
  if (!list.length) return null;
  const max = Math.max(...list.map(([, v]) => v)) || 1;
  return (
    <div style={{ display: "grid", gap: 6, marginTop: 12 }}>
      <div style={{ font: "var(--t-cap)", color: "var(--fg-3)" }}>주요인 (종합지수 기여)</div>
      {list.map(([k, v]) => (
        <div key={k} style={{ display: "grid", gridTemplateColumns: "92px 1fr 38px", alignItems: "center", gap: 8 }}>
          <span style={{ font: "var(--t-cap)", color: "var(--fg-2)" }}>{FACTOR_KO[k] || k}</span>
          <span style={{ height: 7, borderRadius: 999, background: "var(--el)", overflow: "hidden" }}>
            <span style={{ display: "block", height: "100%", width: `${(v / max) * 100}%`,
              background: "linear-gradient(90deg, var(--risk-med), var(--risk-high))", borderRadius: 999 }} />
          </span>
          <span className="tnum" style={{ font: "var(--t-cap)", color: "var(--fg-3)", textAlign: "right" }}>{v.toFixed(2)}</span>
        </div>
      ))}
    </div>
  );
}

// 신체 지도(장기 시스템) 존 — 위험 도메인 조직화(body-map-risk-navigation.plan §3).
// hot = 신체 지도 SVG 상 클릭 영역(viewBox 0 0 100 200).
const ZONES: { id: string; label: string; cards: string[]; hot: { cx: number; cy: number; rx: number; ry: number } }[] = [
  { id: "zone-inpatient", label: "입원·전신", cards: ["inpatient"], hot: { cx: 50, cy: 18, rx: 11, ry: 11 } },
  { id: "zone-resp", label: "폐·호흡", cards: ["pneumonia", "pe"], hot: { cx: 50, cy: 38, rx: 14, ry: 6 } },
  { id: "zone-afib", label: "심방세동", cards: ["afib"], hot: { cx: 42, cy: 48, rx: 5, ry: 5 } },
  { id: "zone-cvd", label: "심혈관·대사", cards: [], hot: { cx: 53, cy: 51, rx: 7, ry: 7 } },
  { id: "zone-liver", label: "간", cards: ["liver"], hot: { cx: 59, cy: 72, rx: 7, ry: 6 } },
  { id: "zone-gi", label: "소화기", cards: ["giBleed", "pancreatitis"], hot: { cx: 46, cy: 80, rx: 7, ry: 6 } },
  { id: "zone-vte", label: "혈관·VTE", cards: ["dvt", "caprini"], hot: { cx: 50, cy: 128, rx: 15, ry: 24 } },
];

function jumpTo(id: string) {
  document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" });
}

/** 존 앵커 내비 — 존별 최고위험 밴드 색 점 + 비선형 점프. */
function ZoneNav({ levels }: { levels: Record<string, Level> }) {
  const onClick = (id: string) => (e: MouseEvent) => { e.preventDefault(); jumpTo(id); };
  return (
    <nav aria-label="위험 도메인 내비게이션"
      style={{ position: "sticky", top: 0, zIndex: 5, display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center",
        padding: "8px 4px", background: "var(--bg, var(--el))", borderBottom: "1px solid var(--border)" }}>
      {ZONES.map((z) => (
        <a key={z.id} href={`#${z.id}`} onClick={onClick(z.id)}
          style={{ display: "inline-flex", alignItems: "center", gap: 6, font: "var(--t-cap)", color: "var(--fg-2)",
            textDecoration: "none", whiteSpace: "nowrap", padding: "4px 11px", borderRadius: 999,
            border: "1px solid var(--border-strong)", background: "var(--el)" }}>
          <span aria-hidden style={{ width: 8, height: 8, borderRadius: 999, flex: "none",
            background: levels[z.id] && levels[z.id] !== "none" ? levelColor(levels[z.id]) : "var(--border-strong)" }} />
          {z.label}
        </a>
      ))}
    </nav>
  );
}

/** 신체 지도 — 존별 위험 색 오버레이 + 장기 클릭 → 해당 존 점프(Phase 2). */
function BodyMap({ levels }: { levels: Record<string, Level> }) {
  return (
    <div style={{ display: "flex", justifyContent: "center", padding: "8px 0" }}>
      <svg width="96" height="192" viewBox="0 0 100 200" role="group" aria-label="신체 지도 위험 내비게이션">
        {/* 실루엣 */}
        <g fill="var(--el)" stroke="var(--border-strong)" strokeWidth="1.5">
          <circle cx="50" cy="18" r="12" />
          <rect x="34" y="32" width="32" height="62" rx="9" />
          <rect x="21" y="34" width="10" height="50" rx="5" /><rect x="69" y="34" width="10" height="50" rx="5" />
          <rect x="37" y="92" width="11" height="72" rx="5" /><rect x="52" y="92" width="11" height="72" rx="5" />
        </g>
        {/* 존 핫스팟(위험 색 오버레이·클릭) */}
        {ZONES.map((z) => {
          const lv = levels[z.id];
          const col = lv && lv !== "none" ? levelColor(lv) : "var(--fg-3)";
          return (
            <ellipse key={z.id} cx={z.hot.cx} cy={z.hot.cy} rx={z.hot.rx} ry={z.hot.ry}
              fill={col} fillOpacity={lv && lv !== "none" ? 0.6 : 0.14} stroke={col} strokeOpacity={0.9}
              style={{ cursor: "pointer" }} tabIndex={0} role="button"
              aria-label={`${z.label}${lv && lv !== "none" ? ` (${lv})` : ""}`}
              onClick={() => jumpTo(z.id)}
              onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); jumpTo(z.id); } }}>
              <title>{z.label}</title>
            </ellipse>
          );
        })}
      </svg>
    </div>
  );
}

const SZ: CSSProperties = { scrollMarginTop: 54 };
const SZG: CSSProperties = { scrollMarginTop: 54, display: "grid", gap: 12 };

export interface RiskTabProps {
  patientId?: string;     // 심방세동 항응고 결정지원(afib-risk) 조회용
  data: any | null;       // risk-projection 응답 data ({ base, whatif, treatments })
  loading?: boolean;
  error?: boolean;
  onWriteback?: () => void;
  consentRequired?: boolean;   // U2: 활력 동의 부재(early-warning consent_required) — 일괄 배너
}

/** 탭⑤ 위험평가 — preferred 강조 + 비교 접이식 + 기여인자(설계서 §4.5/§8.2). */
export default function RiskTab({ patientId, data, loading, error, onWriteback, consentRequired }: RiskTabProps) {
  // 각 카드가 보고한 최고위험 밴드 수집(Phase 2) → 존별 색상·신체지도 오버레이.
  const [cardBands, setCardBands] = useState<Record<string, string>>({});
  const reportBand = useCallback((k: string, b: string) => {
    setCardBands((prev) => (prev[k] === b ? prev : { ...prev, [k]: b }));
  }, []);

  // P1b(A/B 채택·2026-08-26 실측 당시 8종·현 10종[+GBS·BISAP v1.20.83/85]): 번들 1회 프리로드 — HIS 30→7콜·지연 동급.
  // undefined=로딩(카드 렌더 보류) · null=번들 실패→개별 fetch 폴백(스트랭글러) · 객체=프리로드 공급.
  const [bundle, setBundle] = useState<any>(undefined);
  useEffect(() => {
    if (!patientId) return;
    let alive = true;
    limitedFetch(`/api/twin/api/v1/patients/${patientId}/risk-cards`)
      .then((r) => r.json()).then((j) => { if (alive) setBundle(j?.data ?? null); })
      .catch(() => { if (alive) setBundle(null); });
    return () => { alive = false; };
  }, [patientId]);
  const bundleReady = bundle !== undefined;
  if (loading) {
    return <Card title="위험도 평가"><div style={{ display: "grid", gap: 12 }}>
      <Skeleton height={30} width={160} /><Skeleton height={9} /><Skeleton height={60} />
    </div></Card>;
  }
  if (error) return <Card title="위험도 평가"><EmptyState kind="error" action={<Button onClick={onWriteback}>재시도</Button>} /></Card>;
  const base = data?.base;
  if (!base) return <Card title="위험도 평가"><EmptyState kind="empty" /></Card>;
  if (base.pediatric) {
    return <Card title="위험도 평가" tier="derived">
      <EmptyState kind="empty" title="성인 위험모델 미해당" desc="성인 위험모델 적용 대상이 아닙니다(연령 기준)." />
    </Card>;
  }

  const { model, pct } = preferredValue(base);
  const cat = CAT_KO[base.ascvdCategory] || { ko: base.ascvdCategory || "—", level: "none" as RiskLevel };

  // 비교 모델(비-preferred · 산출된 것만)
  const others: { key: string; label: string; val: number | null }[] = [
    { key: "K-CVD", label: "K-CVD", val: base.kcvdAscvd10yrPct },
    { key: "PREVENT", label: "PREVENT", val: base.preventAscvd10yrPct },
    { key: "PCE", label: "ASCVD-PCE", val: base.ascvd10yrPct },
    { key: "SCORE2-AP", label: "SCORE2-AP(범아시아)", val: base.score2apCvd10yrPct },
    { key: "UKPDS", label: "UKPDS(당뇨CHD)", val: base.ukpdsChd10yrPct },
  ].filter((x) => x.key !== model && x.val != null);

  // 근거 추적 — 표시된 CVD 모델 + 종합지수, 신장(eGFR/KDIGO) 근거 키(중복 제거·순서 보존).
  const cvdEvKeys = [...new Set([MODEL_EV_KEY[model], ...others.map((o) => MODEL_EV_KEY[o.key]), "riskindex"].filter(Boolean))];
  const kidneyEvKeys = base.egfr != null ? ["egfr", ...(base.kdigoCkdRisk ? ["kdigo"] : [])] : [];

  // 존별 최고위험 레벨 — 심혈관·대사=주모델 범주, 나머지=카드 보고 밴드 최고(신체지도·앵커 색).
  const zoneLevel: Record<string, Level> = {};
  for (const z of ZONES) {
    zoneLevel[z.id] = z.id === "zone-cvd"
      ? (cat.level as Level)
      : toLevel(maxBand(z.cards.map((k) => cardBands[k])));
  }

  return (
    <div style={{ display: "grid", gap: 12 }}>
    {consentRequired && (
      <div role="note" style={{ padding: "8px 12px", borderRadius: 10, font: "var(--t-cap)", color: "var(--fg-2)",
                                background: "var(--risk-med-bg)", border: "1px solid var(--risk-med)" }}>
        ⚠ 활력(트윈 비탈) 동의가 없어 <b>활력 기반 자동입력(HR·혈압·SpO₂ 등)이 전 카드에서 비활성</b>입니다 —
        각 카드의 &ldquo;✎ 임상 입력&rdquo;으로 값을 직접 넣을 수 있습니다(이번 조회에만 적용).
      </div>
    )}
    <ZoneNav levels={zoneLevel} />
    <BodyMap levels={zoneLevel} />
    <section id="zone-cvd" style={SZG}>
    <Card
      title="위험도 평가"
      tier="derived"
      right={<ProvenanceBadge tier="derived" />}
      disclaimer={base.disclaimer}
    >
      {/* 주모델 */}
      <div style={{ border: "1px solid var(--border)", borderRadius: 12, padding: 16, background: "var(--el)" }}>
        <div style={{ font: "var(--t-cap)", color: "var(--fg-2)", marginBottom: 10 }}>
          주모델: <b style={{ color: "var(--fg)" }}>{model}</b>
          {model === "K-CVD" && <span style={{ color: "var(--risk-low)" }}> · 한국인 검증·preferred</span>}
        </div>
        {pct == null ? (
          <EmptyState kind="empty" title="산출 불가" desc="입력 부족으로 주모델 점수를 산출할 수 없습니다." />
        ) : (
          <RiskGauge value={Number(pct.toFixed?.(1) ?? pct)} level={cat.level} category={cat.ko}
            ariaLabel={`${model} ASCVD 10년 ${pct}퍼센트 ${cat.ko}`} />
        )}
        <ContributorBars contributors={base.contributors} />
        {base.smokerAssumed ? (
          <p style={{ font: "var(--t-cap)", color: "var(--warn)", margin: "8px 0 0" }}>
            ⚠ 흡연 상태 HIS 미제공 → <b>비흡연 가정</b>(흡연 시 위험 과소평가) · 의사결정지원(⑩) What-if로 반영
          </p>
        ) : base.inputs?.smoker ? (
          <p style={{ font: "var(--t-cap)", color: "var(--risk-high)", margin: "8px 0 0" }}>
            🚬 흡연자(HIS 실측) — 위험 산출에 반영됨
          </p>
        ) : null}
        {base.preferredModelNote && (
          <p style={{ font: "var(--t-cap)", color: "var(--fg-3)", margin: "10px 0 0" }}>{base.preferredModelNote}</p>
        )}
      </div>

      {/* 비교 모델(접이식) */}
      {others.length > 0 && (
        <details style={{ marginTop: 12 }}>
          <summary style={{ cursor: "pointer", color: "var(--link)", font: "var(--t-cap)" }}>
            ▼ 다른 모델 비교 {others.length}종
          </summary>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8, marginTop: 8 }}>
            {others.map((o) => (
              <span key={o.key} className="tnum" style={{ font: "var(--t-cap)", color: "var(--fg-2)",
                padding: "5px 10px", borderRadius: 8, border: "1px dashed var(--border-strong)" }}>
                ◇ {o.label} <b style={{ color: "var(--fg)" }}>{Number(o.val).toFixed(1)}%</b>
              </span>
            ))}
          </div>
        </details>
      )}

      {/* 각 모델·종합지수 계산식·출처 추적(인라인 근거) */}
      <div style={{ marginTop: 10 }}><EvidenceDetails keys={cvdEvKeys} /></div>

      {/* ASCVD 위험 범주 설명 자료 */}
      <ReferenceTable
        caption="ASCVD 10년 위험 범주 → 관리 (ACC/AHA 참고)"
        bands={ASCVD_BANDS}
        currentKey={base.ascvdCategory}
        currentLabel="현 범주"
        source="범주: ACC/AHA · 한국인은 K-CVD(preferred) 권장 · 관리는 가이드라인 참고·개별화 · 진단 아님"
      />

      {/* eGFR / CKD + writeback */}
      <div style={{ display: "flex", alignItems: "center", gap: 12, marginTop: 14, flexWrap: "wrap" }}>
        {base.egfr != null && (
          <span className="tnum" style={{ font: "var(--t-cap)", color: "var(--fg-2)" }}>
            eGFR <b style={{ color: "var(--fg)" }}>{base.egfr}</b> {base.ckdStage ? `· CKD ${base.ckdStage}` : ""}
          </span>
        )}
        {base.kdigoCkdRisk && KDIGO_KO[base.kdigoCkdRisk] && (
          <span data-level={KDIGO_KO[base.kdigoCkdRisk].level} className="tnum"
            title={`KDIGO 위험범주 = eGFR단계(${base.ckdStage}) × 알부민뇨(${base.albuminuriaStage}) · ACR ${base.acr ?? "—"} mg/g`}
            style={{ font: "var(--t-cap)", color: "var(--lvl)", background: "var(--lvl-bg)",
              border: "1px solid var(--lvl-bd)", borderRadius: 8, padding: "3px 9px" }}>
            KDIGO {base.albuminuriaStage} · {KDIGO_KO[base.kdigoCkdRisk].ko}
          </span>
        )}
        <span style={{ flex: 1 }} />
        {onWriteback && <Button variant="primary" onClick={onWriteback}>📤 RiskAssessment 차트 저장</Button>}
      </div>
      {kidneyEvKeys.length > 0 && <div style={{ marginTop: 8 }}><EvidenceDetails keys={kidneyEvKeys} /></div>}
    </Card>
    </section>
    {patientId && !bundleReady && <Skeleton height={220} />}
    {patientId && bundleReady && <>
    <section id="zone-afib" style={SZ}><AfibRiskCard patientId={patientId} onBand={reportBand} bandKey="afib" preloaded={bundle?.afib} /></section>
    <section id="zone-resp" style={SZG}>
      <PneumoniaRiskCard patientId={patientId} onBand={reportBand} bandKey="pneumonia" preloaded={bundle?.pneumonia} />
      <PeRiskCard patientId={patientId} onBand={reportBand} bandKey="pe" preloaded={bundle?.pe} />
    </section>
    <section id="zone-pe-severity" style={SZ}>
      <PeSeverityCard patientId={patientId} onBand={reportBand} bandKey="peSeverity" preloaded={bundle?.peSeverity} />
    </section>
    <section id="zone-liver" style={SZ}><LiverRiskCard patientId={patientId} onBand={reportBand} bandKey="liver" preloaded={bundle?.liver} /></section>
    <section id="zone-gi" style={SZG}>
      <GiBleedCard patientId={patientId} onBand={reportBand} bandKey="giBleed" preloaded={bundle?.giBleed} />
      <PancreatitisCard patientId={patientId} onBand={reportBand} bandKey="pancreatitis" preloaded={bundle?.pancreatitis} />
    </section>
    <section id="zone-vte" style={SZG}>
      <DvtRiskCard patientId={patientId} onBand={reportBand} bandKey="dvt" preloaded={bundle?.dvt} />
      <CapriniRiskCard patientId={patientId} onBand={reportBand} bandKey="caprini" preloaded={bundle?.caprini} />
    </section>
    <section id="zone-inpatient" style={SZ}><InpatientRiskCard patientId={patientId} onBand={reportBand} bandKey="inpatient" preloaded={bundle?.inpatient} /></section>
    </>}
    </div>
  );
}
