import { describe, it, expect } from "vitest";
import { render } from "@testing-library/react";
import CardNote, {
  Loading, Unavailable, HisPending, ConsentRequired, MissingInputs, AutoDetected,
} from "../CardNote";

describe("CardNote", () => {
  it("muted tone은 ⚠ 접두 없음, warn tone은 ⚠ 접두 포함", () => {
    const { container: muted } = render(<CardNote tone="muted">본문</CardNote>);
    expect(muted.textContent).toBe("본문");
    const { container: warn } = render(<CardNote tone="warn">경고</CardNote>);
    expect(warn.textContent).toBe("⚠ 경고");
  });

  it("기본 tone은 muted(⚠ 없음)", () => {
    const { container } = render(<CardNote>x</CardNote>);
    expect(container.textContent).toBe("x");
  });
});

describe("CardNote 프리셋 — 문구 통일", () => {
  it("Loading", () => {
    expect(render(<Loading />).container.textContent).toBe("산출 중…");
  });

  it("Unavailable — reason 유무", () => {
    expect(render(<Unavailable reason="나이·성별" />).container.textContent).toBe("나이·성별 부족 — 산출 불가");
    expect(render(<Unavailable />).container.textContent).toBe("산출 불가");
  });

  it("HisPending — effect 유무·warn", () => {
    const { container } = render(<HisPending fields="석고·응고인자" effect="임상 입력 시 점수 상향" />);
    expect(container.textContent).toBe("⚠ 석고·응고인자 미포함(HIS 데이터모델 대기) — 임상 입력 시 점수 상향");
    expect(render(<HisPending fields="X" />).container.textContent).toBe("⚠ X 미포함(HIS 데이터모델 대기)");
  });

  it("ConsentRequired", () => {
    expect(render(<ConsentRequired fields="RR/혈압" />).container.textContent)
      .toBe("활력 동의 필요 — RR/혈압 수동 입력 시 반영");
  });

  it("MissingInputs — warn", () => {
    expect(render(<MissingInputs items="RR·SBP" />).container.textContent)
      .toBe("⚠ 결측(RR·SBP) — 0 처리됨, 점수 과소평가 가능(임상 확인)");
  });

  it("AutoDetected", () => {
    expect(render(<AutoDetected>악성종양·과거 VTE</AutoDetected>).container.textContent)
      .toBe("자동감지: 악성종양·과거 VTE");
  });
});
