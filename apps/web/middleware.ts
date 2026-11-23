import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

function localDevAdminEnabled(): boolean {
  return process.env.NODE_ENV !== "production" && process.env.ASK_BHALO_DEV_ROLE === "ADMIN";
}

export function middleware(request: NextRequest) {
  const { pathname } = request.nextUrl;
  if (!pathname.startsWith("/admin")) {
    return NextResponse.next();
  }
  if (localDevAdminEnabled()) {
    return NextResponse.next();
  }
  const key = request.cookies.get("askbhalo_admin_key")?.value;
  const expected = process.env.ASKBHALO_ADMIN_API_KEY || "askbhalo_dev_admin";
  if (!key || key !== expected) {
    const url = request.nextUrl.clone();
    url.pathname = "/account";
    url.searchParams.set("next", pathname);
    return NextResponse.redirect(url);
  }
  return NextResponse.next();
}

export const config = {
  matcher: ["/admin", "/admin/:path*"],
};
