// 경로 traversal 방어 (보안 크리티컬) — Next 런타임 비의존 순수 함수라 단위 테스트 가능.
// 배경(A3): /api/twin/.../imaging/staged/ 세션 예외 + 인코딩된 `..%2F` 로 프록시 path.join+fetch
// 정규화를 유도해 인증 없이 PHI 라우트에 도달하던 취약점. 인코딩/다중인코딩 상위경로를 차단.

/** pathname(인코딩 가능)에 상위경로/역슬래시 성분이 있으면 true. */
export function hasTraversal(rawPath: string): boolean {
  let decoded = rawPath;
  for (let i = 0; i < 3; i++) {          // 다중 인코딩(%252F=%2F 등) 방어
    try {
      const d = decodeURIComponent(decoded);
      if (d === decoded) break;
      decoded = d;
    } catch {
      break;
    }
  }
  return (
    rawPath.includes("..") ||
    decoded.includes("..") ||
    /%2e/i.test(rawPath) ||
    /%2f/i.test(rawPath) ||
    /%5c/i.test(rawPath) ||
    decoded.includes("\\")
  );
}

/** staged 서명 토큰 예외 — **단일 세그먼트**만 허용(뒤에 `/` 없음). 토큰: token_id.exp.sig */
export const STAGED_RE = /^\/api\/twin\/api\/v1\/imaging\/staged\/[A-Za-z0-9._-]+$/;

/** 프록시 catch-all 세그먼트 배열에 상위경로/빈 성분이 있으면 true(심층방어 2차 게이트). */
export function badSegments(path: string[]): boolean {
  return path.some((s) => s === ".." || s === "." || s === "" || s.includes("\\"));
}
