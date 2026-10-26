"use client";

import { useState } from "react";
import type { CSSProperties } from "react";

/** U1 임상 입력(perf-ux-enhancement.plan) — 위험 카드의 백엔드 오버라이드 query를 화면에서 입력.
 *  원칙: **이번 조회에만 적용·기록 저장 아님**(온디맨드) · 자동감지값은 "자동" 옵션으로 표시(정정 모델).
 *  bool 필드는 3상태(자동[미지정]/예/아니오) — 미지정이면 백엔드 자동감지가 그대로 적용된다. */

export interface InputField {
  name: string;                    // query 파라미터명(백엔드 계약)
  label: string;                   // 표시 라벨
  type: "bool" | "number" | "choice";
  options?: { value: string; label: string }[];  // choice 전용(예: Child-Pugh 복수 등급)
  csv?: string;                    // 설정 시 "예"면 이 이름의 CSV 파라미터에 name 추가(Caprini factors —
                                   // 백엔드가 자동감지∪입력 합집합이라 '추가만' 가능·제거 불가)
  hint?: string;                   // 단위·설명(예: "mmHg", "임상 판단")
  auto?: string;                   // 자동감지/자동추출 현재값 표시(예: "감지됨", "85")
}

/** 폼 값(""=미지정 제외) → query string(csv 필드는 그룹 파라미터로 합침). 테스트 대상 순수 함수. */
export function buildQuery(values: Record<string, string>, fields: InputField[] = []): string {
  const meta = new Map(fields.map((f) => [f.name, f]));
  const parts: string[] = [];
  const csvGroups: Record<string, string[]> = {};
  for (const [k, v] of Object.entries(values)) {
    if (v === "" || v == null) continue;
    const f = meta.get(k);
    if (f?.csv) {
      if (v === "true") (csvGroups[f.csv] ??= []).push(k);
      continue;                    // "아니오"는 미표현(백엔드 합집합 semantics — 추가만)
    }
    parts.push(`${encodeURIComponent(k)}=${encodeURIComponent(v)}`);
  }
  for (const [g, names] of Object.entries(csvGroups)) parts.push(`${g}=${encodeURIComponent(names.join(","))}`);
  return parts.join("&");
}

const cap: CSSProperties = { font: "var(--t-cap)", color: "var(--fg-3)" };
const ctl: CSSProperties = {
  font: "var(--t-cap)", padding: "3px 6px", borderRadius: 6,
  border: "1px solid var(--border)", background: "var(--bg-elev)", color: "var(--fg-1)",
};

export default function ClinicalInputs({ fields, onApply, appliedQuery }: {
  fields: InputField[];
  onApply: (query: string) => void;      // ""=초기화(자동값으로 복귀)
  appliedQuery?: string;                 // 현재 적용 중인 query(배지 표시)
}) {
  const [values, setValues] = useState<Record<string, string>>({});
  const set = (name: string, v: string) => setValues((s) => ({ ...s, [name]: v }));
  const applied = !!appliedQuery;

  return (
    <details style={{ marginTop: 2 }}>
      <summary style={{ cursor: "pointer", font: "var(--t-cap)", color: "var(--link, var(--accent))", listStyle: "none" }}>
        ✎ 임상 입력{applied ? " · 적용됨" : ""} <span style={cap}>(이번 조회에만 적용 · 기록 저장 아님)</span>
      </summary>
      <div style={{ display: "grid", gap: 6, marginTop: 8, padding: 10, borderRadius: 10,
                    border: "1px dashed var(--border-strong)", background: "var(--bg)" }}>
        {fields.map((f) => (
          <label key={f.name} style={{ display: "grid", gridTemplateColumns: "minmax(120px, 1fr) 110px", gap: 8, alignItems: "center", font: "var(--t-cap)", color: "var(--fg-2)" }}>
            <span>
              {f.label}
              {f.hint && <span style={cap}> · {f.hint}</span>}
              {f.auto != null && <span style={cap}> · 자동: {f.auto}</span>}
            </span>
            {f.type === "bool" ? (
              <select style={ctl} value={values[f.name] ?? ""} onChange={(e) => set(f.name, e.target.value)}
                aria-label={f.label}>
                <option value="">자동(미지정)</option>
                <option value="true">예</option>
                {!f.csv && <option value="false">아니오</option>}
              </select>
            ) : f.type === "choice" ? (
              <select style={ctl} value={values[f.name] ?? ""} onChange={(e) => set(f.name, e.target.value)}
                aria-label={f.label}>
                <option value="">자동(미지정)</option>
                {(f.options ?? []).map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
              </select>
            ) : (
              <input style={ctl} type="number" inputMode="decimal" placeholder="자동"
                value={values[f.name] ?? ""} onChange={(e) => set(f.name, e.target.value)}
                aria-label={f.label} />
            )}
          </label>
        ))}
        <div style={{ display: "flex", gap: 8, marginTop: 2 }}>
          <button onClick={() => onApply(buildQuery(values, fields))}
            style={{ ...ctl, cursor: "pointer", color: "var(--link)", fontWeight: 600 }}>
            적용(이번 조회)
          </button>
          <button onClick={() => { setValues({}); onApply(""); }}
            style={{ ...ctl, cursor: "pointer" }}>
            초기화(자동값)
          </button>
        </div>
        <p style={{ ...cap, margin: 0 }}>
          입력은 저장되지 않으며 이 화면의 재계산에만 쓰입니다. 자동(미지정) 항목은 문제목록/활력 자동감지가 적용됩니다.
        </p>
      </div>
    </details>
  );
}
