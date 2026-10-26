import type { ReactNode } from "react";
import { cn } from "./types";

export type EmptyKind = "empty" | "gate" | "no-vitals" | "error" | "stale" | "loading";

export interface EmptyStateProps {
  kind: EmptyKind;
  title?: string;
  desc?: ReactNode;
  action?: ReactNode;
}

// "데이터 없음 ≠ 정상" — 6상태 보편 패턴(설계서 §6)
const PRESET: Record<EmptyKind, { ico: string; title: string; desc: string; mod?: string }> = {
  loading:     { ico: "…", title: "불러오는 중", desc: "" },
  empty:       { ico: "∅", title: "기록 없음", desc: "표시할 데이터가 없습니다." },
  gate:        { ico: "🔒", title: "동의 필요", desc: "환자 트윈/WeRU.B 활용 동의 후 표시됩니다.", mod: "tw-empty--gate" },
  "no-vitals": { ico: "🩺", title: "활력 미보유", desc: "최근 활력징후가 없어 산출할 수 없습니다.", mod: "tw-empty--gate" },
  error:       { ico: "⚠", title: "일시 오류", desc: "외부 서비스 오류 · 잠시 후 재시도하세요.", mod: "tw-empty--error" },
  stale:       { ico: "⏱", title: "최신 아님", desc: "수집된 지 시간이 지난 데이터입니다." },
};

/** 빈/동의/에러/신선도 상태 — 명시적 화면(빈칸 금지). */
export default function EmptyState({ kind, title, desc, action }: EmptyStateProps) {
  const p = PRESET[kind];
  return (
    <div className={cn("tw-empty", p.mod)} role={kind === "error" ? "alert" : "status"}>
      <div className="tw-empty__ico" aria-hidden>{p.ico}</div>
      <div className="tw-empty__title">{title ?? p.title}</div>
      {(desc ?? p.desc) && <div className="tw-empty__desc">{desc ?? p.desc}</div>}
      {action && <div className="tw-empty__action">{action}</div>}
    </div>
  );
}
