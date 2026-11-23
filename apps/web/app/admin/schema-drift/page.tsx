import { adminApiGet } from "@/lib/api";

export default async function SchemaDriftPage() {
  let payload: Record<string, unknown> | null = null;
  try {
    payload = await adminApiGet<Record<string, unknown>>("/internal/v1/schema-drift");
  } catch {
    payload = null;
  }
  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Admin · Schema</p>
      <h1 className="mt-3 font-serif text-4xl">Schema drift</h1>
      <p className="mt-3 max-w-3xl text-muted">
        Publisher field-contract changes recorded against catalog scans.
      </p>
      <article className="mt-8 rounded-lg border border-line bg-white p-6">
        <p className="text-xs uppercase tracking-wide text-muted">{String(payload?.status || "unavailable")}</p>
        <p className="mt-3 leading-7 text-muted">{String(payload?.note || "Schema drift is unavailable.")}</p>
        <p className="mt-4 text-sm">Last catalog scan: {String(payload?.last_catalog_scan || "—")}</p>
      </article>
    </div>
  );
}
