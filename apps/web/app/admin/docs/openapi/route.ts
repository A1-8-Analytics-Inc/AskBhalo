import { cookies } from "next/headers";
import { NextResponse } from "next/server";
import { ADMIN_COOKIE, resolveApiBase } from "@/lib/api";

export async function GET() {
  const key = cookies().get(ADMIN_COOKIE)?.value;
  if (!key) {
    return NextResponse.json({ error: "Administrator authentication required." }, { status: 401 });
  }
  const upstream = await fetch(`${resolveApiBase()}/admin/openapi.json`, {
    headers: { "X-API-Key": key },
    cache: "no-store",
  });
  const body = await upstream.text();
  return new NextResponse(body, {
    status: upstream.status,
    headers: { "content-type": "application/json" },
  });
}
