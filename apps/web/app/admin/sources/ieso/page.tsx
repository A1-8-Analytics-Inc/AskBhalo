import { IesoCatalog } from "@/components/ieso-catalog";
import { adminApiGet } from "@/lib/api";

export default async function IesoSourcesPage() {
  let summary: Record<string, unknown> | null = null;
  let datasets: Array<Record<string, unknown>> = [];
  try {
    summary = await adminApiGet<Record<string, unknown>>("/internal/v1/sources/ieso");
    const payload = await adminApiGet<{ data: Array<Record<string, unknown>> }>("/internal/v1/sources/ieso/datasets");
    datasets = payload.data;
  } catch {
    summary = null;
  }

  const scan = (summary?.last_catalog_scan as Record<string, unknown> | undefined) || null;
  const categories = Object.keys((summary?.by_category as Record<string, number> | undefined) || {});

  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Sources · IESO</p>
      <h1 className="mt-3 font-serif text-4xl">IESO Data Directory</h1>
      <p className="mt-3 max-w-3xl text-muted">
        Every currently listed IESO report is catalogued here. Featured Reports is a presentation grouping, not a
        subject domain. Cataloguing does not ingest files.
      </p>
      {summary ? (
        <dl className="mt-10 grid gap-4 border-y border-line py-6 text-sm sm:grid-cols-2 lg:grid-cols-3">
          {[
            ["Publisher", String(summary.publisher)],
            ["Jurisdiction", String(summary.jurisdiction)],
            ["Domain", String(summary.domain)],
            ["Datasets catalogued", String(summary.datasets_catalogued)],
            ["Productized", String(summary.productized)],
            ["Ingestion ready", String(summary.ingestion_ready)],
            [
              "Last catalog scan",
              scan?.completed_at ? String(scan.completed_at).slice(0, 19).replace("T", " ") : "—",
            ],
          ].map(([k, v]) => (
            <div key={k}>
              <dt className="text-muted">{k}</dt>
              <dd className="mt-1 text-ink">{v}</dd>
            </div>
          ))}
        </dl>
      ) : (
        <p className="mt-8 text-muted">Catalog unavailable. Run the IESO catalog scan and start the API.</p>
      )}
      <div className="mt-10">
        <IesoCatalog datasets={datasets as never} categories={categories} />
      </div>
    </div>
  );
}
