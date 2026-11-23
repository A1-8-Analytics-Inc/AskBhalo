import { adminApiGet } from "@/lib/api";

export default async function ReconciliationPage() {
  let payload: Record<string, unknown> | null = null;
  try {
    payload = await adminApiGet<Record<string, unknown>>("/internal/v1/reconciliation");
  } catch {
    payload = null;
  }
  const latest = (payload?.latest_ingestion as Record<string, unknown> | null) || null;
  const missing = (payload?.documented_missing_observations as Array<Record<string, unknown>>) || [];
  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Admin · Reconciliation</p>
      <h1 className="mt-3 font-serif text-4xl">Reconciliation</h1>
      <p className="mt-3 max-w-3xl text-muted">
        Record-count reconciliation from the latest source ingestion into the published product.
      </p>
      {!latest ? (
        <p className="mt-8 text-muted">No ingestion to reconcile.</p>
      ) : (
        <dl className="mt-8 grid gap-4 border-y border-line py-6 text-sm sm:grid-cols-2 lg:grid-cols-4">
          {[
            ["Discovered", latest.source_records_discovered],
            ["Parsed", latest.source_records_parsed],
            ["Standardized", latest.source_records_standardized],
            ["Published", latest.source_records_published],
            ["Quality rejected", latest.source_records_quality_rejected],
            ["Duplicates", latest.source_records_duplicate],
            ["Quality origin", latest.quality_origin],
            ["Completeness", latest.completeness_state],
          ].map(([k, v]) => (
            <div key={String(k)}>
              <dt className="text-muted">{String(k)}</dt>
              <dd className="mt-1">{String(v ?? "—")}</dd>
            </div>
          ))}
        </dl>
      )}
      <h2 className="mt-10 font-serif text-2xl">Documented missing observations</h2>
      <p className="mt-3 text-sm text-muted">{missing.length} recorded.</p>
    </div>
  );
}
