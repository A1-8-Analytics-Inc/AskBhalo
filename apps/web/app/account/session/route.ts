import { cookies } from "next/headers";
import { NextResponse } from "next/server";
import { ADMIN_COOKIE, CUSTOMER_COOKIE } from "@/lib/api";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export async function POST(request: Request) {
  const body = await request.json().catch(() => ({}));
  const apiKey = String(body.apiKey || "").trim();
  if (!apiKey) {
    return NextResponse.json({ error: "API key is required." }, { status: 400 });
  }
  const adminCheck = await fetch(`${API_BASE}/internal/v1/admin/overview`, {
    headers: { "X-API-Key": apiKey },
    cache: "no-store",
  });
  if (adminCheck.ok) {
    cookies().set(ADMIN_COOKIE, apiKey, {
      httpOnly: true,
      sameSite: "lax",
      path: "/",
      maxAge: 60 * 60 * 24 * 7,
    });
    cookies().delete(CUSTOMER_COOKIE);
    return NextResponse.json({ role: "admin" });
  }
  const product = await fetch(
    `${API_BASE}/api/v1/products/energy.ontario.electricity_demand/data?limit=1`,
    { headers: { "X-API-Key": apiKey }, cache: "no-store" }
  );
  if (product.ok) {
    const payload = await product.json();
    cookies().set(CUSTOMER_COOKIE, apiKey, {
      httpOnly: true,
      sameSite: "lax",
      path: "/",
      maxAge: 60 * 60 * 24 * 7,
    });
    cookies().delete(ADMIN_COOKIE);
    return NextResponse.json({
      role: "customer",
      history_limit_years: payload.access?.history_limit_years,
    });
  }
  return NextResponse.json({ error: "Invalid API key." }, { status: 401 });
}

export async function DELETE() {
  cookies().delete(ADMIN_COOKIE);
  cookies().delete(CUSTOMER_COOKIE);
  return NextResponse.json({ ok: true });
}
