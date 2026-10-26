import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import InsightRail from "@/components/chart/InsightRail";

const high = {
  overview: { patientTwin: { riskLevel: "high", riskScore: 0.7 }, alerts: [] },
  news2: { status: "ok", news2: { total: 11 } },
  risk: { base: { ascvdCategory: "high", ckdStage: "G3a", inputs: { hba1c: 8.2 } } },
};

describe("InsightRail recommended actions (rule-based)", () => {
  it("derives prioritized actions from clinical data", () => {
    render(<InsightRail {...high} />);
    expect(screen.getByText("긴급 평가")).toBeInTheDocument();    // NEWS2 11 ≥7
    expect(screen.getByText("위험 검토")).toBeInTheDocument();    // riskLevel high
    expect(screen.getByText("지질 관리")).toBeInTheDocument();    // ASCVD high
    expect(screen.getByText("신기능 주의")).toBeInTheDocument();  // CKD G3a
    expect(screen.getByText("혈당 관리")).toBeInTheDocument();    // HbA1c 8.2
  });

  it("jumps to the right tab on action click", () => {
    const onJump = vi.fn();
    render(<InsightRail {...high} onJump={onJump} />);
    fireEvent.click(screen.getByText("긴급 평가"));
    expect(onJump).toHaveBeenCalledWith("vitals");
    fireEvent.click(screen.getByText("신기능 주의"));
    expect(onJump).toHaveBeenCalledWith("labs");
  });

  it("shows no-action fallback for a stable patient", () => {
    render(<InsightRail
      overview={{ patientTwin: { riskLevel: "low", riskScore: 0.2 }, alerts: [] }}
      news2={{ status: "ok", news2: { total: 1 } }}
      risk={{ base: { ascvdCategory: "low", ckdStage: "G1", inputs: { hba1c: 5.5 } } }} />);
    expect(screen.getByText(/권고된 즉각 조치 없음/)).toBeInTheDocument();
  });

  it("handles null data gracefully (loading)", () => {
    render(<InsightRail overview={null} news2={null} risk={null} />);
    expect(screen.getByText("임상 인사이트")).toBeInTheDocument();
  });
});
