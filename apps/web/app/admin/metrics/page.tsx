import Link from "next/link";
import { adminApiGet } from "@/lib/api";

export default async function MetricsPage() {
  let metrics: Array<Record<string, unknown>> = [];
  try {
    const payload = await adminApiGet<{ data: Array<Record<string, unknown>> }>("/internal/v1/metrics");
    metrics = payload.data;
  } catch {
    metrics = [];
  }

  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Governance · Metrics</p>
      <h1 className="mt-3 font-serif text-4xl">Metric registry</h1>
      <p className="mt-3 max-w-3xl text-muted">
        Only validated and certified metrics are marketed as trusted Ask Bhalo measures. Draft metrics exist so
        forecast and consumption concepts can be governed before those sources are ingested.
      </p>
      <div className="mt-10 grid gap-4">
        {metrics.length === 0 ? (
          <p className="text-muted">No metrics registered. Run seed and the IESO catalog scan.</p>
        ) : (
          metrics.map((row) => (
            <Link
              key={String(row.metric_slug)}
              href={`/admin/metrics/${row.metric_slug}`}
              className="rounded-lg border border-line bg-white p-6 hover:border-teal"
            >
              <div className="flex flex-wrap items-start justify-between gap-3">
                <h2 className="font-serif text-2xl">{String(row.metric)}</h2>
                <span className="rounded-full border border-line px-2 py-0.5 text-xs uppercase tracking-wide text-muted">
                  {String(row.certification_status)}
                  {row.metric_health ? ` · ${String(row.metric_health)}` : ""}
                </span>
              </div>
              <p className="mt-3 text-sm leading-6 text-muted">{String(row.business_definition)}</p>
              <p className="mt-4 text-xs uppercase tracking-wide text-muted">
                {String(row.unit)} · {String(row.time_grain)} · {String(row.geographic_grain)}
              </p>
            </Link>
          ))
        )}
      </div>
    </div>
  );
}
