// Redis 싱글톤(twin-net의 twin-redis) — SMART per-user 토큰을 twin-api와 공유(write-back IDOR 방지).
import { createClient } from "redis";

type Client = ReturnType<typeof createClient>;
let client: Client | null = null;
let connecting: Promise<Client> | null = null;

export async function redis(): Promise<Client | null> {
  const url = process.env.TWIN_REDIS_URL;
  if (!url) return null;
  if (client?.isOpen) return client;
  if (!connecting) {
    const c = createClient({ url });
    c.on("error", () => { /* 연결 오류는 무시 — write-back은 토큰 부재 시 SMART 재진입 요구 */ });
    connecting = c.connect().then(() => { client = c; return c; }).finally(() => { connecting = null; });
  }
  return connecting;
}
