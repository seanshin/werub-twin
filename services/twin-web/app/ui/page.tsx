"use client";

import { useState } from "react";
import {
  Card, StatusChip, ProvenanceBadge, RiskGauge, TabBar, EmptyState,
  Skeleton, Sparkline, Button, type TabItem,
} from "@/components/ui";

const TABS: TabItem[] = [
  { key: "summary", label: "요약" },
  { key: "problems", label: "문제목록" },
  { key: "vitals", label: "활력·NEWS2", badge: 2 },
  { key: "labs", label: "검사" },
  { key: "risk", label: "위험평가" },
  { key: "meds", label: "투약" },
];

const Section = ({ title, children }: { title: string; children: React.ReactNode }) => (
  <div style={{ display: "grid", gap: 12 }}>
    <h2 style={{ font: "var(--t-h1)", margin: "8px 0 0" }}>{title}</h2>
    {children}
  </div>
);

/** 디자인 시스템 쇼케이스 (P0) — 모든 컴포넌트·상태 시각 검증. */
export default function UIShowcase() {
  const [tab, setTab] = useState("risk");
  return (
    <div className="tw-light"><main style={{ maxWidth: 1100, margin: "0 auto", padding: "28px 20px 80px", display: "grid", gap: 28 }}>
      <header style={{ display: "grid", gap: 6 }}>
        <h1 style={{ font: "var(--t-display)", margin: 0 }}>디자인 시스템 — P0</h1>
        <p style={{ color: "var(--fg-2)", margin: 0 }}>
          의무기록형 UX · 토큰 · 출처 시각언어 · 컴포넌트 라이브러리 ·{" "}
          <span style={{ color: "var(--fg-3)" }}>docs/02-design/features/ux-medical-record-redesign.design.md</span>
        </p>
      </header>

      <Section title="핵심지표 칩 (StatusChip)">
        <div style={{ display: "flex", flexWrap: "wrap", gap: 10 }}>
          <StatusChip icon="🫀" label="NEWS2" value="11" level="high" showLevelTag />
          <StatusChip icon="📈" label="위험" value="0.52" level="high" showLevelTag />
          <StatusChip icon="🩸" label="eGFR" value="45" level="med" tag="G3b" />
          <StatusChip icon="💧" label="SpO₂" value="96" level="low" />
          <StatusChip icon="💊" label="투약" value="8제" level="none" />
          <StatusChip icon="⚠" label="알림" value="2" level="high" onClick={() => alert("알림 탭 이동")} />
          <StatusChip label="체온" level="none" value={<Skeleton width={28} height={12} />} />
        </div>
        <p style={{ color: "var(--fg-3)", font: "var(--t-cap)", margin: 0 }}>
          색맹 안전: 레벨 도트가 색+형태(●채움 / ◐반 / ○빔)로 중복 부호화.
        </p>
      </Section>

      <Section title="출처 배지 (ProvenanceBadge)">
        <div style={{ display: "flex", flexWrap: "wrap", gap: 10 }}>
          <ProvenanceBadge tier="his" />
          <ProvenanceBadge tier="ai" />
          <ProvenanceBadge tier="derived" />
          <ProvenanceBadge tier="unverified" />
        </div>
      </Section>

      <Section title="출처 시각언어 — 카드 4티어 (Card)">
        <div style={{ display: "grid", gap: 12, gridTemplateColumns: "repeat(auto-fit,minmax(230px,1fr))" }}>
          <Card title="검사결과" tier="his" right={<ProvenanceBadge tier="his" />}>
            <div className="tnum" style={{ font: "var(--t-num)" }}>LDL 142 · HDL 38 · TC 210</div>
          </Card>
          <Card title="임상 서사" tier="ai" right={<ProvenanceBadge tier="ai" />}
            disclaimer="디지털 트윈 자동 산출 · 임상 판단을 대체하지 않습니다.">
            <div style={{ color: "var(--fg-2)" }}>상태: 혈당 조절 불량, 신기능 저하 추세…</div>
          </Card>
          <Card title="위험 추세" tier="derived" right={<ProvenanceBadge tier="derived" />}>
            <Sparkline points={[0.38, 0.41, 0.47, 0.52]} level="high" width={120} height={28} /> ↗ 악화 0.04/일
          </Card>
          <Card title="종합지수" tier="unverified" right={<ProvenanceBadge tier="unverified" />}
            disclaimer="비검증 종합지수 — 임상 의사결정 근거로 사용하지 마십시오.">
            <div className="tnum" style={{ font: "var(--t-h1)", color: "var(--warn)" }}>68</div>
          </Card>
        </div>
      </Section>

      <Section title="위험 게이지 (RiskGauge)">
        <div style={{ display: "grid", gap: 12, gridTemplateColumns: "repeat(auto-fit,minmax(260px,1fr))" }}>
          <Card title="ASCVD 10년 — K-CVD(검증·preferred)" tier="derived">
            <RiskGauge value={18.4} level="high" category="고위험" />
          </Card>
          <Card title="SCORE2-AP (범아시아·검증)" tier="derived">
            <RiskGauge value={6.0} level="low" category="저위험" />
          </Card>
        </div>
      </Section>

      <Section title="차트 분할표 (TabBar)">
        <Card>
          <TabBar items={TABS} value={tab} onChange={setTab} />
          <div style={{ padding: "16px 4px", color: "var(--fg-2)" }}>
            선택: <b style={{ color: "var(--fg)" }}>{tab}</b> · ←/→ 키로 이동 가능
          </div>
        </Card>
      </Section>

      <Section title="상태 처리 (EmptyState · 6상태)">
        <div style={{ display: "grid", gap: 12, gridTemplateColumns: "repeat(auto-fit,minmax(230px,1fr))" }}>
          <Card><EmptyState kind="loading" /></Card>
          <Card><EmptyState kind="empty" /></Card>
          <Card><EmptyState kind="gate" action={<Button variant="ghost">동의 확인</Button>} /></Card>
          <Card><EmptyState kind="no-vitals" /></Card>
          <Card><EmptyState kind="error" action={<Button>재시도</Button>} /></Card>
          <Card><EmptyState kind="stale" desc="마지막 수집 12분 전 — 최신 데이터가 아닐 수 있습니다." /></Card>
        </div>
      </Section>

      <Section title="버튼 (Button) & 로딩">
        <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
          <Button variant="primary">📤 차트에 저장</Button>
          <Button>다른 모델 비교</Button>
          <Button variant="ghost">번역</Button>
          <Button busy>저장</Button>
          <Button disabled>비활성</Button>
          <Skeleton width={160} height={36} radius={10} />
        </div>
      </Section>
    </main></div>
  );
}
