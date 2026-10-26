"use client";

import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import dynamic from "next/dynamic";
import { TabBar, EmptyState, Skeleton, type TabItem } from "@/components/ui";
import FaceSheet from "@/components/chart/FaceSheet";
import RiskTab from "@/components/chart/RiskTab";
import VitalsTab from "@/components/chart/VitalsTab";
import LabsTab from "@/components/chart/LabsTab";
import MedsTab from "@/components/chart/MedsTab";
import HandoffTab from "@/components/chart/HandoffTab";
import AuditTab from "@/components/chart/AuditTab";
import SummaryTab from "@/components/chart/SummaryTab";
import ProblemsTab from "@/components/chart/ProblemsTab";
import InsightRail from "@/components/chart/InsightRail";

const api = (p: string) => `/api/twin${p}`;

// 트윈시각화(Three.js)는 해당 탭 진입 시에만 로드 — 차트 초기 번들에서 three 분리(C1).
const TwinVizTab = dynamic(() => import("@/components/chart/TwinVizTab"), {
  ssr: false,
  loading: () => <Skeleton height={320} />,
});
// P3(perf-ux-enhancement.plan): 무거운 탭(영상·추세 차트·CDS)도 진입 시 로드 — 초기 번들 축소.
const ImagingTab = dynamic(() => import("@/components/chart/ImagingTab"), { ssr: false, loading: () => <Skeleton height={240} /> });
const TrendTab = dynamic(() => import("@/components/chart/TrendTab"), { ssr: false, loading: () => <Skeleton height={240} /> });
const CdsTab = dynamic(() => import("@/components/chart/CdsTab"), { ssr: false, loading: () => <Skeleton height={240} /> });

const TABS: TabItem[] = [
  { key: "summary", label: "요약" },
  { key: "problems", label: "문제목록" },
  { key: "vitals", label: "활력·NEWS2" },
  { key: "labs", label: "검사" },
  { key: "risk", label: "위험평가" },
  { key: "meds", label: "투약" },
  { key: "imaging", label: "영상" },
  { key: "trend", label: "경과·추세" },
  { key: "twin", label: "트윈시각화" },
  { key: "cds", label: "의사결정지원" },
  { key: "handoff", label: "인계" },
  { key: "audit", label: "감사" },
];

/**
 * 의무기록형 환자 차트(P1 셸) — 표지 + 분할표 + 위험평가 수직 슬라이스(라이브).
 * 스트랭글러: 기존 /patient/[id] 무영향, 신규 /chart 경로로 점진 전환.
 */
export default function PatientChart() {
  const { id } = useParams<{ id: string }>();
  const [tab, setTab] = useState("summary");
  // P2 keep-mounted(perf-ux-enhancement.plan): 방문한 탭은 마운트 유지(display:none) →
  // 탭 재방문 시 refetch 0(HIS 호출·지연 절감). 세션 메모리 상태 유지 — PHI 저장 아님(새로고침 시 소멸).
  const [visited, setVisited] = useState<string[]>(["summary"]);
  const [epoch, setEpoch] = useState(0);           // ↻ 갱신: key 교체로 방문 탭 상태 초기화
  const [loadedAt, setLoadedAt] = useState<string | null>(null);
  const [ov, setOv] = useState<any>(null);
  const [news2, setNews2] = useState<any>(null);
  const [risk, setRisk] = useState<any>(null);
  const [riskErr, setRiskErr] = useState(false);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true); setRiskErr(false);
    // 3개 병렬 호출(각자 별도 HISClient/커넥션 → 진짜 병렬, wall-clock≈max). 실측상 통합 단일호출보다 빠름.
    const j = (p: string) => fetch(api(p)).then((x) => x.json()).catch(() => null);
    const [o, n, r] = await Promise.all([
      j(`/api/v1/patients/${id}/overview`),
      j(`/api/v1/patients/${id}/early-warning`),
      j(`/api/v1/patients/${id}/risk-projection`),
    ]);
    setOv(o?.data ?? null);
    setNews2(n?.data ?? null);
    if (r?.data) setRisk(r.data); else setRiskErr(true);
    setLoading(false);
    setLoadedAt(new Date().toLocaleTimeString("ko-KR", { hour: "2-digit", minute: "2-digit" }));
  }, [id]);

  useEffect(() => { load(); }, [load]);

  const switchTab = (t: string) => {
    setTab(t);
    setVisited((v) => (v.includes(t) ? v : [...v, t]));
  };

  const refresh = () => {                            // 셸+방문 탭 전체 재조회(명시적 갱신)
    setEpoch((e) => e + 1);
    setVisited([tab]);
    load();
  };

  const jump = (t: string) => {
    switchTab(t);
    if (typeof document !== "undefined") document.getElementById("tw-panel")?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  const tabsWithBadges = TABS.map((t) =>
    t.key === "summary" && ov?.alerts?.length ? { ...t, badge: ov.alerts.length } : t);

  return (
    <main className="tw-light" style={{ minHeight: "100vh" }}>
      <a href="#tw-panel" className="tw-skip">본문 바로가기</a>
      <div style={{ position: "sticky", top: 0, zIndex: 20 }}>
        <nav aria-label="전역 탐색" style={{ background: "var(--bg-elev)", borderBottom: "1px solid var(--border)" }}>
          <div style={{ maxWidth: 1100, margin: "0 auto", padding: "7px 20px", display: "flex", alignItems: "center", gap: 16, font: "var(--t-cap)" }}>
            <a href="/" style={{ color: "var(--link)", textDecoration: "none", fontWeight: 600 }}>← 환자 목록</a>
            <a href="/ops" style={{ color: "var(--fg-2)", textDecoration: "none" }}>🩺 운영 콘솔</a>
            <span style={{ flex: 1 }} />
            {loadedAt && <span style={{ color: "var(--fg-3)" }} title="셸 데이터 조회 시각">조회 {loadedAt}</span>}
            <button onClick={refresh} title="셸·방문한 탭 전체 재조회"
              style={{ background: "none", border: "1px solid var(--border)", borderRadius: 6, padding: "2px 8px",
                       color: "var(--link)", cursor: "pointer", font: "var(--t-cap)" }}>
              ↻ 갱신
            </button>
            <span style={{ color: "var(--fg-3)" }}>🗂 의무기록 차트</span>
            <a href="/manual" title="사용 매뉴얼 — 화면·모델·안전 원칙 안내"
              style={{ color: "var(--link)", textDecoration: "none", fontWeight: 600 }}>📖 매뉴얼</a>
          </div>
        </nav>
        <FaceSheet overview={ov} news2={news2} loading={loading} onJump={jump} />
        <div style={{ background: "var(--bg)", borderBottom: "1px solid var(--border)" }}>
          <div style={{ maxWidth: 1100, margin: "0 auto", padding: "0 20px" }}>
            <TabBar items={tabsWithBadges} value={tab} onChange={switchTab} />
          </div>
        </div>
      </div>

      <div className="tw-chart-grid">
      <div id="tw-panel" role="tabpanel">
        {/* P2 keep-mounted: 방문한 탭만 마운트하되 이후 유지(display:none) — 재방문 refetch 0 */}
        {visited.map((k) => (
          <div key={`${k}-${epoch}`} style={k === tab ? undefined : { display: "none" }} aria-hidden={k !== tab}>
            {k === "summary" ? (
              <SummaryTab overview={ov} news2={news2} risk={risk} onJump={jump} />
            ) : k === "problems" ? (
              <ProblemsTab patientId={id} base={risk?.base} onJump={jump} />
            ) : k === "risk" ? (
              <RiskTab patientId={id} data={risk} loading={loading} error={riskErr && !loading} onWriteback={load}
                consentRequired={news2?.status === "consent_required"} />
            ) : k === "vitals" ? (
              <VitalsTab patientId={id} />
            ) : k === "labs" ? (
              <LabsTab base={risk?.base} patientId={id} loading={loading} />
            ) : k === "meds" ? (
              <MedsTab patientId={id} />
            ) : k === "imaging" ? (
              <ImagingTab patientId={id} />
            ) : k === "trend" ? (
              <TrendTab patientId={id} />
            ) : k === "twin" ? (
              <TwinVizTab patientId={id} />
            ) : k === "cds" ? (
              <CdsTab patientId={id} base={risk?.base} />
            ) : k === "handoff" ? (
              <HandoffTab patientId={id} />
            ) : k === "audit" ? (
              <AuditTab patientId={id} />
            ) : (
              <EmptyState
                kind="empty"
                title="구현 예정 (로드맵 단계)"
                desc={`'${TABS.find((t) => t.key === k)?.label}' 탭은 P2~P6에서 디자인 시스템으로 구현됩니다. 위험평가 탭이 P1 수직 슬라이스입니다.`}
              />
            )}
          </div>
        ))}
      </div>
      <aside className="tw-rail" aria-label="임상 인사이트·추천 액션">
        <InsightRail overview={ov} news2={news2} risk={risk} onJump={jump} />
      </aside>
      </div>
    </main>
  );
}
