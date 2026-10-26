"use client";

import { ReactNode } from "react";

/**
 * 위험 카드 하단 보조 메시지(입력 가용성·자동감지·경고)의 통일된 렌더.
 * 카드마다 제각각이던 색/문구/아이콘을 한 곳으로 모아 일관성을 보장(D2).
 *
 * - tone="muted": 중립 캡션(회색) — 로딩·자동감지·산출 불가·동의 안내.
 * - tone="warn" : 주의(앰버·⚠ 자동 접두) — HIS 대기·결측/과소평가·불일치.
 *
 * 반복되는 의미는 프리셋(Loading·Unavailable·HisPending·ConsentRequired·
 * MissingInputs·AutoDetected)으로 문구까지 통일한다. 일회성 경고는 base CardNote로.
 */
export type NoteTone = "muted" | "warn";

const TONE_COLOR: Record<NoteTone, string> = {
  muted: "var(--fg-3)",
  warn: "var(--risk-med)",
};

export default function CardNote({ tone = "muted", children }: { tone?: NoteTone; children: ReactNode }) {
  return (
    <div style={{ font: "var(--t-cap)", color: TONE_COLOR[tone] }}>
      {tone === "warn" && "⚠ "}
      {children}
    </div>
  );
}

/** 로딩 중(전 카드 공통). */
export const Loading = () => <CardNote>산출 중…</CardNote>;

/** 산출 불가 — 입력 부족. reason 예: "나이·성별". 미지정 시 일반 문구. */
export const Unavailable = ({ reason }: { reason?: string }) => (
  <CardNote>{reason ? `${reason} 부족 — 산출 불가` : "산출 불가"}</CardNote>
);

/** HIS 데이터모델 미보유 필드 대기. effect 예: "임상 입력 시 점수 상향". */
export const HisPending = ({ fields, effect }: { fields: string; effect?: string }) => (
  <CardNote tone="warn">
    {fields} 미포함(HIS 데이터모델 대기){effect ? ` — ${effect}` : ""}
  </CardNote>
);

/** 활력 동의 필요 — detail 예: "RR/혈압", "HR>100". */
export const ConsentRequired = ({ fields }: { fields: string }) => (
  <CardNote>활력 동의 필요 — {fields} 수동 입력 시 반영</CardNote>
);

/** 결측 입력 → 0 처리·점수 과소평가 가능. */
export const MissingInputs = ({ items }: { items: string }) => (
  <CardNote tone="warn">결측({items}) — 0 처리됨, 점수 과소평가 가능(임상 확인)</CardNote>
);

/** 자동감지된 항목(문제목록·HIS 등). children에 항목 나열. */
export const AutoDetected = ({ children }: { children: ReactNode }) => (
  <CardNote>자동감지: {children}</CardNote>
);
