import Link from "next/link";
import { RelationshipGraph } from "@/components/relationship-graph";
import { adminApiGet } from "@/lib/api";

export default async function MetricDetailPage({ params }: { params: { slug: string } }) {
  let metric: Record<string, unknown> | null = null;
  let lineage: Record<string, unknown> | null = null;
  try {
    metric = await adminApiGet<Record<string, unknown>>(`/internal/v1/metrics/${params.slug}`);
    lineage = await adminApiGet<Record<string, unknown>>(`/internal/v1/metrics/${params.slug}/lineage`);
  } catch {
    metric = null;
  }
  if (!metric) {
    return (
      <div className="mx-auto max-w-6xl px-6 py-16">
        <h1 className="font-serif text-3xl">Metric unavailable</h1>
      </div>
    );
  }
  const products = (metric.data_products as Array<Record<string, string>>) || [];
  const sources = (metric.source_datasets as Array<Record<string, string>>) || [];
  const fields = (metric.source_fields as Array<Record<string, string>>) || [];
  const related = (metric.related_metrics as Array<Record<string, string>>) || [];
  const quality = metric.quality_rules as { linked_rule_ids?: string[]; latest_results?: Array<Record<string, string>> };

  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Metrics</p>
      <div className="mt-3 flex flex-wrap items-end justify-between gap-4">
        <h1 className="font-serif text-4xl">{String(metric.metric)}</h1>
        <span className="rounded-full border border-line px-3 py-1 text-xs uppercase tracking-wide">
          {String(metric.certification_status)} · v{String(metric.current_version)}
        </span>
      </div>
      <dl className="mt-8 grid gap-4 border-y border-line py-6 text-sm sm:grid-cols-2 lg:grid-cols-4">
        {[
          ["Certification", String(metric.certification_status)],
          ["Metric health", String(metric.metric_health || "unknown")],
          ["Source health", String(metric.source_health || "unknown")],
          ["Product version", String(metric.current_product_version || metric.current_version)],
          ["Freshness", String(metric.freshness || "—")],
          ["Completeness", String(metric.completeness || "—")],
          ["Quality", String(metric.quality_status || "—")],
          ["Lineage", String(metric.lineage_status || "declared")],
        ].map(([k, v]) => (
          <div key={k}>
            <dt className="text-muted">{k}</dt>
            <dd className="mt-1 capitalize text-ink">{v}</dd>
          </div>
        ))}
      </dl>
      <section className="mt-10 grid gap-8 lg:grid-cols-2">
        <article>
          <h2 className="font-serif text-2xl">Metric definition</h2>
          <p className="mt-3 leading-7 text-muted">{String(metric.business_definition)}</p>
          <p className="mt-3 text-sm leading-6 text-muted">{String(metric.technical_definition)}</p>
        </article>
        <article>
          <h2 className="font-serif text-2xl">Formula</h2>
          <pre className="mt-3 overflow-x-auto rounded-lg bg-ink p-4 text-sm text-paper">{String(metric.formula)}</pre>
          {metric.known_limitations ? (
            <p className="mt-3 text-sm text-muted">Limitation: {String(metric.known_limitations)}</p>
          ) : null}
        </article>
      </section>
      <section className="mt-12 grid gap-8 md:grid-cols-2">
        <Block title="Source datasets" empty="None linked.">
          {sources.map((row) => (
            <Link key={row.dataset_slug} href={`/admin/sources/ieso/${row.dataset_slug}`} className="block border-b border-line py-2">
              {row.dataset_name}{" "}
              <span className="text-xs uppercase text-muted">
                {row.role}
                {row.planned ? " · planned" : ""}
                {row.dependency_lifecycle ? ` · ${row.dependency_lifecycle}` : ""}
              </span>
            </Link>
          ))}
        </Block>
        <Block title="Source fields" empty="None linked.">
          {fields.map((row) => (
            <div key={row.canonical_field_name} className="border-b border-line py-2">
              {row.source_field_name} → {row.canonical_field_name}
            </div>
          ))}
        </Block>
        <Block title="Data products" empty="None linked.">
          {products.map((row) => (
            <Link key={row.slug} href={`/admin/products/${row.slug}`} className="block border-b border-line py-2">
              {row.name}
            </Link>
          ))}
        </Block>
        <Block title="Related metrics" empty="None linked.">
          {related.map((row) => (
            <Link key={row.slug} href={`/admin/metrics/${row.slug}`} className="block border-b border-line py-2">
              {row.display_name} <span className="text-xs uppercase text-muted">{row.relationship_type}</span>
            </Link>
          ))}
        </Block>
      </section>
      <section className="mt-12">
        <h2 className="font-serif text-2xl">Quality</h2>
        <p className="mt-3 text-sm text-muted">
          Linked rules: {(quality?.linked_rule_ids || []).join(", ") || "none"}
        </p>
      </section>
      <section className="mt-12">
        <h2 className="font-serif text-2xl">History</h2>
        <p className="mt-3 text-sm text-muted">Current version {String(metric.current_version)}. Certification changes are additive in the registry.</p>
      </section>
      <section className="mt-12">
        <h2 className="font-serif text-2xl">Lineage</h2>
        <p className="mt-3 max-w-3xl text-muted">{String(lineage?.narrative || "")}</p>
        <div className="mt-6">
          <RelationshipGraph
            focusId={String(metric.metric_slug)}
            nodes={((lineage?.nodes as Array<{ type: string; id: string; label: string }>) || [])}
            edges={((lineage?.edges as Array<{ from_id: string; to_id: string; relationship: string }>) || [])}
          />
        </div>
      </section>
    </div>
  );
}

function Block({ title, empty, children }: { title: string; empty: string; children: React.ReactNode }) {
  const has = Array.isArray(children) ? children.length > 0 : Boolean(children);
  return (
    <article className="rounded-lg border border-line bg-white p-5 text-sm">
      <h3 className="font-serif text-xl">{title}</h3>
      <div className="mt-3">{has ? children : <p className="text-muted">{empty}</p>}</div>
    </article>
  );
}
