import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import ConnectedSystems from "@/components/chart/ConnectedSystems";

describe("ConnectedSystems — 장기 커플링 흐름", () => {
  it("3개 문서화 커플링 + 라이브 값 주석 렌더", () => {
    render(<ConnectedSystems data={{ organs: { kidney: { egfr: 55 }, lungs: { spo2: 96 }, heart: { beatBpm: 78 } } }} />);
    expect(screen.getByText(/신장 → 약물 동태 → 심혈관/)).toBeInTheDocument();
    expect(screen.getByText(/대사\(혈당\) → 심혈관/)).toBeInTheDocument();
    expect(screen.getByText(/호흡 → 순환/)).toBeInTheDocument();
    expect(screen.getByText(/eGFR 55/)).toBeInTheDocument();
    expect(screen.getByText(/임상 판단 대체 아님/)).toBeInTheDocument();
  });
});
