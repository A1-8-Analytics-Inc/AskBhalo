import { ApiRequestError, apiFailureKind } from "@/lib/api-error";

const COPY: Record<string, string> = {
  unavailable:
    "API unavailable. This page is not empty — the Ask Bhalo API could not be reached.",
  unauthorized: "Unauthorized. Sign in as an administrator to load this data.",
  server: "Server error. The API returned an error; this is not an empty dataset.",
  client: "The API rejected this request. This is not an empty dataset.",
};

export function AdminErrorBanner({ error }: { error: unknown }) {
  if (!error) return null;
  const kind = apiFailureKind(error);
  const detail = error instanceof Error ? error.message : "Unknown API error";
  return (
    <div className="mt-6 rounded-md border border-line bg-white p-4 text-sm" role="alert">
      <p className="font-medium">{COPY[kind]}</p>
      <p className="mt-2 font-mono text-xs text-muted">{detail}</p>
      {error instanceof ApiRequestError && error.status != null ? (
        <p className="mt-1 text-xs text-muted">HTTP {error.status}</p>
      ) : null}
    </div>
  );
}
