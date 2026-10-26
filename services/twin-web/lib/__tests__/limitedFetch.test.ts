import { describe, it, expect, vi } from "vitest";
import { limitedFetch } from "@/lib/limitedFetch";

describe("limitedFetch — 동시성 제한(HIS 버스트 완화)", () => {
  it("10개 요청이 동시 4개 상한으로 웨이브 처리·전부 완료", async () => {
    let cur = 0, max = 0;
    global.fetch = vi.fn(() => {
      cur += 1; max = Math.max(max, cur);
      return new Promise((resolve) => setTimeout(() => { cur -= 1; resolve({} as Response); }, 20));
    }) as unknown as typeof fetch;
    await Promise.all(Array.from({ length: 10 }, () => limitedFetch("/x")));
    expect(max).toBe(4);          // 동시 4 초과 없음
    expect(cur).toBe(0);          // 전부 해제(드레인 정상)
  });
});
