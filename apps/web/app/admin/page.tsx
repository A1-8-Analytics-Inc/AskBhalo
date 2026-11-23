import { AdminErrorBanner } from "@/components/admin-error-banner";
import { adminApiGet } from "@/lib/api";
import Link from "next/link";

function fmt(value: unknown): string {
  if (!value) return "—";
  return String(value).slice(0, 19).replace("T", " ");
}

export default async function AdminOverviewPage() {
  let overview: Record<string, unknown> | null = null;
  let error: unknown = null;
  try {
    overview = await adminApiGet<Record<string, unknown>>("/internal/v1/admin/overview");
  } catch (exc) {
    error = exc;
    overview = null;
  }
  const lastCapture = (overview?.last_capture as Record<string, unknown> | null) || null;
  const lastIngestion = (overview?.last_ingestion as Record<string, unknown> | null) || null;
  const lastScan = (overview?.last_catalog_scan as Record<string, unknown> | null) || null;
  const degraded = (overview?.degraded_products as Array<Record<string, string>>) || [];
  const publishers = (overview?.active_publishers as Array<Record<string, string>>) || [];

  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Admin</p>
      <h1 className="mt-3 font-serif text-4xl">Operator overview</h1>
      <p className="mt-3 max-w-3xl text-muted">
        How Ask Bhalo produced, governed and operates published data. This console is not a customer surface.
      </p>
      <AdminErrorBanner error={error} />
      {!overview && !error ? (
        <p className="mt-10 text-muted">Overview unavailable. Confirm the API is running and you are signed in as an administrator.</p>
      ) : !overview ? null : (
        <>
          <dl className="mt-10 grid gap-4 border-y border-line py-6 text-sm sm:grid-cols-2 lg:grid-cols-4">
            {[
              ["Active publishers", String(overview.publisher_count)],
              ["Catalogued datasets", String(overview.catalogued_datasets)],
              ["Failed captures", String(overview.failed_captures)],
              ["Stale sources", String(overview.stale_sources)],
              ["Schema changes (last scan)", String(overview.schema_changes)],
              ["Healthy products", String(overview.healthy_products)],
              ["Metrics requiring review", String(overview.metrics_requiring_review)],
              ["Glossary stewardship", String(overview.glossary_terms_requiring_stewardship)],
              ["Unresolved quality issues", String(overview.unresolved_quality_issues)],
              ["Last capture", fmt(lastCapture?.attempted_at)],
              ["Last ingestion", fmt(lastIngestion?.started_at)],
              ["Last catalog scan", fmt(lastScan?.completed_at)],
            ].map(([k, v]) => (
              <div key={k}>
                <dt className="text-muted">{k}</dt>
                <dd className="mt-1 text-ink">{v}</dd>
              </div>
            ))}
          </dl>
          <section className="mt-10 grid gap-6 md:grid-cols-2">
            <article className="rounded-lg border border-line bg-white p-6">
              <h2 className="font-serif text-2xl">Publishers</h2>
              <ul className="mt-4 space-y-2 text-sm">
                {publishers.map((row) => (
                  <li key={row.slug}>
                    <Link href={`/admin/sources/${row.slug}`} className="text-teal hover:underline">
                      {row.name}
                    </Link>
                  </li>
                ))}
              </ul>
            </article>
            <article className="rounded-lg border border-line bg-white p-6">
              <h2 className="font-serif text-2xl">Degraded products</h2>
              {degraded.length === 0 ? (
                <p className="mt-4 text-sm text-muted">No degraded products.</p>
              ) : (
                <ul className="mt-4 space-y-2 text-sm">
                  {degraded.map((row) => (
                    <li key={row.slug}>
                      <Link href={`/admin/products/${row.slug}`} className="text-teal hover:underline">
                        {row.name}
                      </Link>{" "}
                      <span className="uppercase text-muted">{row.product_health}</span>
                    </li>
                  ))}
                </ul>
              )}
            </article>
          </section>
        </>
      )}
    </div>
  );
}
