import type { ReactNode } from "react";

export interface TabItem {
  key: string;
  label: ReactNode;
  /** 우상단 카운트 배지(예: 활성 알림 수) */
  badge?: number;
}

export interface TabBarProps {
  items: TabItem[];
  value: string;
  onChange: (key: string) => void;
  ariaLabel?: string;
}

/**
 * 차트 분할표(탭) — 컨트롤드. roving 화살표 이동·하단 그라데이션 인디케이터.
 * role=tablist/tab(설계서 §5/§11.1).
 */
export default function TabBar({ items, value, onChange, ariaLabel = "환자 차트 섹션" }: TabBarProps) {
  const idx = Math.max(0, items.findIndex((t) => t.key === value));
  const onKey = (e: React.KeyboardEvent) => {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    e.preventDefault();
    const next = e.key === "ArrowRight" ? (idx + 1) % items.length : (idx - 1 + items.length) % items.length;
    onChange(items[next].key);
  };
  return (
    <div className="tw-tabs" role="tablist" aria-label={ariaLabel} onKeyDown={onKey}>
      {items.map((t) => {
        const selected = t.key === value;
        return (
          <button
            key={t.key}
            role="tab"
            type="button"
            aria-selected={selected}
            tabIndex={selected ? 0 : -1}
            className="tw-tab"
            onClick={() => onChange(t.key)}
          >
            {t.label}
            {t.badge ? <span className="tw-tab__badge tnum">{t.badge}</span> : null}
            <span className="tw-tab__line" aria-hidden />
          </button>
        );
      })}
    </div>
  );
}
