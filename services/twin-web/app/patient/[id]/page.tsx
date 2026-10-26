import { redirect } from "next/navigation";

// 스트랭글러 컷오버 — 옛 Patient-360을 신규 의무기록형 차트(/chart)로 영구 이전.
// 미들웨어가 ?t= 런치 토큰을 검증하므로 쿼리를 보존해 리다이렉트(토큰 인증 유지).
// 옛 단일스크롤 페이지 코드는 git 이력에 보존(필요 시 git show <이전커밋>:...page.tsx).
export default async function PatientLegacyRedirect({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { id } = await params;
  const sp = await searchParams;
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(sp)) {
    if (typeof v === "string") qs.set(k, v);
    else if (Array.isArray(v)) v.forEach((x) => qs.append(k, x));
  }
  const q = qs.toString();
  redirect(`/patient/${id}/chart${q ? `?${q}` : ""}`);
}
