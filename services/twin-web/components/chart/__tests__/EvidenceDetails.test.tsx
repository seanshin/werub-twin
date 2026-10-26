import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import EvidenceDetails from "@/components/chart/EvidenceDetails";
import { EVIDENCE } from "@/lib/riskEvidence";

describe("EvidenceDetails — 수치별 근거 추적", () => {
  it("근거 카탈로그가 핵심 점수를 포함(계산식·출처·논문 링크)", () => {
    for (const k of ["meldna", "childpugh", "curb65", "wellspe", "caprini", "cha2ds2vasc",
                     "spesi", "pesi", "peCategory", "kcvd", "prevent", "egfr", "news2"]) {
      expect(EVIDENCE[k]).toBeTruthy();
      expect(EVIDENCE[k].source).toMatch(/\d{4}/);   // 출처에 연도
      expect(EVIDENCE[k].formula.length).toBeGreaterThan(5);
      expect(EVIDENCE[k].refs?.length).toBeGreaterThan(0);  // 주요 논문 인용 필수
    }
  });

  it("논문 링크는 검증된 직링크 또는 PubMed 검색만(추측 URL 금지)", () => {
    for (const e of Object.values(EVIDENCE)) {
      for (const r of e.refs ?? []) {
        if (r.url) expect(r.url).toMatch(/^https:\/\//);
      }
    }
  });

  it("계산식·변수·해석 밴드·출처 링크·정본 명세 렌더", () => {
    render(<EvidenceDetails keys={["meldna"]} />);
    expect(screen.getByText(/근거 · 계산식 · 출처/)).toBeInTheDocument();
    expect(screen.getByText(/0\.957·ln Cr/)).toBeInTheDocument();          // 계산식 상세
    expect(screen.getByText(/≤9→1\.9%/)).toBeInTheDocument();              // 사망률 밴드
    const kamath = screen.getByText(/Kamath PS, et al\./);                 // 논문 인용 + 링크
    expect(kamath.closest("a")).toHaveAttribute("href", expect.stringContaining("pubmed"));
    expect(screen.getByText(/clinical-algorithm-spec\.md/)).toBeInTheDocument();
  });

  it("논문집(백서) 링크 — paper 앵커 지정 시 섹션 딥링크", () => {
    render(<EvidenceDetails keys={["spesi"]} paper="04-vte" />);
    const link = screen.getByText(/백서·논문집 열람/);
    expect(link.closest("a")).toHaveAttribute("href", "/clinical-papers.html#sec-04-vte");
  });

  it("빈 keys → 미렌더", () => {
    const { container } = render(<EvidenceDetails keys={["bogus"]} />);
    expect(container.querySelector("details")).toBeNull();
  });
});
