import { ApiRequestError } from "@/lib/api-error";

export const ADMIN_COOKIE = "askbhalo_admin_key";
export const CUSTOMER_COOKIE = "askbhalo_customer_key";

/**
 * Resolve the FastAPI base URL.
 * - Server (RSC / route handlers): Vercel binding ASKBHALO_API_URL, then NEXT_PUBLIC_API_URL, else localhost.
 * - Browser: NEXT_PUBLIC_API_URL, else same-origin (public /api and /internal rewrites).
 * Do not set ASKBHALO_API_URL yourself on Vercel; the service binding injects it.
 */
export function resolveApiBase(): string {
  const binding = process.env.ASKBHALO_API_URL;
  const publicUrl = process.env.NEXT_PUBLIC_API_URL;
  if (typeof window === "undefined") {
    return (binding || publicUrl || "http://localhost:8000").replace(/\/$/, "");
  }
  return (publicUrl || "").replace(/\/$/, "");
}

export function isLocalDevAdmin(): boolean {
  return process.env.NODE_ENV !== "production" && process.env.ASK_BHALO_DEV_ROLE === "ADMIN";
}

export function frontendRuntime() {
  return {
    frontend_package_version: "0.1.0",
    frontend_mode: process.env.NODE_ENV || "development",
    frontend_build_id: process.env.NEXT_PUBLIC_BUILD_ID || "local-dev",
    frontend_build_timestamp: process.env.NEXT_PUBLIC_BUILD_TIME || "dev-server",
    api_base_url: resolveApiBase() || "(same-origin)",
    local_dev_admin: isLocalDevAdmin(),
  };
}

export async function apiGet<T>(path: string, apiKey?: string): Promise<T> {
  const headers: Record<string, string> = {};
  if (apiKey) headers["X-API-Key"] = apiKey;
  let response: Response;
  try {
    response = await fetch(`${resolveApiBase()}${path}`, { cache: "no-store", headers });
  } catch (exc) {
    throw new ApiRequestError(path, null, exc instanceof Error ? exc.message : "Network error");
  }
  if (!response.ok) {
    throw new ApiRequestError(path, response.status);
  }
  return response.json() as Promise<T>;
}

export async function adminApiGet<T>(path: string): Promise<T> {
  const { cookies } = await import("next/headers");
  const key =
    cookies().get(ADMIN_COOKIE)?.value ||
    (isLocalDevAdmin() ? process.env.ASKBHALO_ADMIN_API_KEY || "askbhalo_dev_admin" : undefined);
  return apiGet<T>(path, key);
}

export function apiUrl(path: string): string {
  return `${resolveApiBase()}${path}`;
}

export type ProductSummary = {
  slug: string;
  name: string;
  domain: string;
  jurisdiction: string;
  owner: string;
  product_status: string;
  version: string;
  update_frequency: string;
  freshness_target: string;
  access_tier: string;
  grain: string;
  description: string;
  source_count: number;
  last_refreshed_at: string | null;
  historical_start: string | null;
  historical_end: string | null;
  quality_status: string | null;
  publisher_name: string | null;
  composition_status?: string | null;
  product_health?: string | null;
  product_maturity?: string | null;
  product_coverage?: string | null;
  current_release_scope?: string | null;
  product_family?: string | null;
  completeness_state?: string | null;
  quality_origin?: string | null;
  source_health?: string | null;
  pipeline_health?: string | null;
};

export type Envelope<T> = {
  product: string;
  product_slug: string;
  product_version: string;
  source: string;
  retrieved_at: string;
  quality_status: string;
  grain: string;
  frequency: string;
  pagination?: { limit: number; offset: number; returned: number; total: number | null };
  data: T[];
};
