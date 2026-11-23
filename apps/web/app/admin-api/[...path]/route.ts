import { cookies } from "next/headers";
import { NextResponse } from "next/server";
import { ADMIN_COOKIE } from "@/lib/api";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export async function GET(request: Request, { params }: { params: { path: string[] } }) {
  const key = cookies().get(ADMIN_COOKIE)?.value;
  if (!key) {
    return NextResponse.json({ error: "Administrator authentication required." }, { status: 401 });
  }
  const search = new URL(request.url).search;
  const path = params.path.join("/");
  const upstream = await fetch(`${API_BASE}/internal/v1/${path}${search}`, {
    headers: { "X-API-Key": key },
    cache: "no-store",
  });
  const body = await upstream.text();
  return new NextResponse(body, {
    status: upstream.status,
    headers: { "content-type": upstream.headers.get("content-type") || "application/json" },
  });
}
