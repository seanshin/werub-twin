import type { ButtonHTMLAttributes, ReactNode } from "react";
import { cn } from "./types";

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: "default" | "primary" | "ghost";
  busy?: boolean;
  children?: ReactNode;
}

/** 기본 버튼 — busy 시 스피너·비활성(설계서 §10 writeback 등). */
export default function Button({ variant = "default", busy, children, className, disabled, ...rest }: ButtonProps) {
  return (
    <button
      type="button"
      className={cn("tw-btn", variant === "primary" && "tw-btn--primary", variant === "ghost" && "tw-btn--ghost", className)}
      disabled={disabled || busy}
      aria-busy={busy || undefined}
      {...rest}
    >
      {busy ? "처리 중…" : children}
    </button>
  );
}
