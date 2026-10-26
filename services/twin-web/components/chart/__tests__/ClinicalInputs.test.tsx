import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import ClinicalInputs, { buildQuery } from "@/components/chart/ClinicalInputs";

describe("ClinicalInputs — U1 임상 입력(이번 조회에만 적용·미저장)", () => {
  it("buildQuery: 미지정(빈값) 제외·인코딩", () => {
    expect(buildQuery({ a: "true", b: "", c: "120", d: "false" })).toBe("a=true&c=120&d=false");
    expect(buildQuery({})).toBe("");
    expect(buildQuery({ x: "3 5" })).toBe("x=3%205");
  });

  it("buildQuery: csv 필드는 그룹 파라미터로 합침(Caprini factors — 추가만)", () => {
    const fields = [
      { name: "hit", label: "HIT", type: "bool" as const, csv: "factors" },
      { name: "plaster_cast", label: "석고", type: "bool" as const, csv: "factors" },
      { name: "bmi", label: "BMI", type: "number" as const },
    ];
    expect(buildQuery({ hit: "true", plaster_cast: "true", bmi: "31" }, fields))
      .toBe("bmi=31&factors=hit%2Cplaster_cast");
    expect(buildQuery({ hit: "false" }, fields)).toBe("");   // csv는 '예'만 표현(합집합 semantics)
  });

  it("bool 3상태(자동/예/아니오)·number 입력 → 적용 시 query 전달", () => {
    const onApply = vi.fn();
    render(<ClinicalInputs onApply={onApply} fields={[
      { name: "troponin_elevated", label: "트로포닌 상승", type: "bool" },
      { name: "sbp", label: "SBP", type: "number", hint: "mmHg" },
    ]} />);
    fireEvent.change(screen.getByLabelText("트로포닌 상승"), { target: { value: "true" } });
    fireEvent.change(screen.getByLabelText("SBP"), { target: { value: "85" } });
    fireEvent.click(screen.getByText("적용(이번 조회)"));
    expect(onApply).toHaveBeenCalledWith("troponin_elevated=true&sbp=85");
  });

  it("초기화 → 빈 query(자동값 복귀) · 미저장 마이크로카피 고정", () => {
    const onApply = vi.fn();
    render(<ClinicalInputs onApply={onApply} fields={[{ name: "a", label: "A", type: "bool" }]} />);
    fireEvent.click(screen.getByText("초기화(자동값)"));
    expect(onApply).toHaveBeenCalledWith("");
    expect(screen.getByText(/기록 저장 아님/)).toBeInTheDocument();
    expect(screen.getByText(/입력은 저장되지 않으며/)).toBeInTheDocument();
  });

  it("적용 중이면 '적용됨' 배지 · 자동감지값 표시", () => {
    render(<ClinicalInputs onApply={() => {}} appliedQuery="a=true" fields={[
      { name: "a", label: "A", type: "bool", auto: "감지" },
    ]} />);
    expect(screen.getByText(/적용됨/)).toBeInTheDocument();
    expect(screen.getByText(/자동: 감지/)).toBeInTheDocument();
  });
});
