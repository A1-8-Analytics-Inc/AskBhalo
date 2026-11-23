import { OebCatalog } from "@/components/oeb-catalog";
import { adminApiGet } from "@/lib/api";

export default async function OebSourcesPage() {
  let summary: Record<string, unknown> | null = null;
  let datasets: Array<Record<string, unknown>> = [];
  try {
    summary = await adminApiGet<Record<string, unknown>>("/internal/v1/publishers/oeb");
    const payload = await adminApiGet<{ data: Array<Record<string, unknown>> }>("/internal/v1/sources/oeb/datasets");
    datasets = payload.data;
  } catch {
    summary = null;
  }
  const scan = (summary?.last_catalog_scan as Record<string, unknown> | undefined) || null;

  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Admin · Publishers · OEB</p>
      <h1 className="mt-3 font-serif text-4xl">Ontario Energy Board</h1>
      <p className="mt-3 max-w-3xl text-muted">
        Open Data inventory, utility reference data, and RRR profiling. Commercial SKUs live under Ontario Electricity
        Distributor Intelligence. This catalog itself is not a customer product.
      </p>
      {summary ? (
        <dl className="mt-10 grid gap-4 border-y border-line py-6 text-sm sm:grid-cols-2 lg:grid-cols-3">
          {[
            ["Publisher", String(summary.publisher)],
            ["Jurisdiction", String(summary.jurisdiction)],
            ["Type", String(summary.publisher_type || "Regulator")],
            ["Catalogued datasets", String(summary.datasets_catalogued)],
            ["Profiled datasets", String(summary.profiled_datasets ?? "—")],
            ["Ingested datasets", String(summary.ingested_datasets ?? 0)],
            ["Commercial products", String(summary.commercial_products ?? 0)],
            [
              "Last catalog scan",
              scan?.completed_at ? String(scan.completed_at).slice(0, 19).replace("T", " ") : "—",
            ],
            ["Catalog changes", String(summary.catalog_changes ?? scan?.change_events ?? 0)],
          ].map(([k, v]) => (
            <div key={k}>
              <dt className="text-muted">{k}</dt>
              <dd className="mt-1 text-ink">{v}</dd>
            </div>
          ))}
        </dl>
      ) : (
        <p className="mt-8 text-muted">
          Catalog unavailable. Run <code>python -m data_platform.cli catalog oeb</code> and start the API.
        </p>
      )}
      <div className="mt-10">
        <OebCatalog datasets={datasets as never} />
      </div>
    </div>
  );
}
