// 동시 요청 제한 fetch — 차트 로드 시 위험 카드 등이 HIS FHIR를 대량 동시 호출해
// HIS rate limit(≈600/min) 순간 초과 → 429 → 502를 유발하던 버스트를 소스(브라우저)에서 완화.
// PHI 캐싱 아님(요청 자체는 그대로 발생·순서만 제한) → non-storage 원칙 무관.

const MAX_CONCURRENT = 4;
let active = 0;
const waiters: Array<() => void> = [];

function acquire(): Promise<void> {
  if (active < MAX_CONCURRENT) {
    active += 1;
    return Promise.resolve();
  }
  return new Promise<void>((resolve) => waiters.push(resolve));
}

function release(): void {
  const next = waiters.shift();
  if (next) {
    next();           // active 유지(대기자에게 슬롯 인계)
  } else {
    active -= 1;
  }
}

/** 트윈 API 요청을 전역 동시성 상한(4)으로 제한. 카드가 많아도 HIS 호출 버스트 완화. */
export async function limitedFetch(input: RequestInfo | URL, init?: RequestInit): Promise<Response> {
  await acquire();
  try {
    return await fetch(input, init);
  } finally {
    release();
  }
}
