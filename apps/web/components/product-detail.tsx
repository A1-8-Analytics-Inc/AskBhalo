"use client";

import { useState } from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { Envelope, ProductSummary } from "@/lib/api";

const TABS = [
  "Overview",
  "Actual Demand",
  "Forecasts",
  "Forecast Performance",
  "Data Assets",
  "Metrics",
  "Sources",
  "Quality",
  "Lineage",
  "Dictionary",
  "API",
  "Documentation",
] as const;

type Props = {
  product: ProductSummary;
  hourly: Envelope<Record<string, unknown>> | null;
  daily: Envelope<Record<string, unknown>> | null;
  annual: Envelope<Record<string, unknown>> | null;
  quality: Record<string, unknown> | null;
  lineage: Record<string, unknown> | null;
  health: Record<string, unknown> | null;
  metrics: Record<string, string>[];
  schema: Record<string, unknown> | null;
  assets?: Array<Record<string, string>>;
  sources?: Array<Record<string, string>>;
  dictionary?: Array<Record<string, string>>;
  forecasts?: Array<Record<string, unknown>>;
  performance?: Record<string, unknown> | null;
  csvUrl: string;
  parquetUrl: string;
};

export function ProductDetail({
  product,
  hourly,
  daily,
  annual,
  quality,
  lineage,
  health,
  metrics,
  schema,
  assets = [],
  sources = [],
  dictionary = [],
  forecasts = [],
  performance = null,
  csvUrl,
  parquetUrl,
}: Props) {
  const [tab, setTab] = useState<(typeof TABS)[number]>("Overview");
  const hourlyRows = (hourly?.data || []) as Array<Record<string, unknown>>;
  const hourlyChrono = [...hourlyRows].reverse();
  const dailyRows = (daily?.data || []) as Array<Record<string, unknown>>;
  const annualRows = (annual?.data || []) as Array<Record<string, unknown>>;
  const qualityRows = ((quality?.results as Array<Record<string, string>>) || []).slice();
  const lineageNodes = ((lineage?.nodes as Array<Record<string, string>>) || []).slice();
  const lineageEdges = ((lineage?.edges as Array<Record<string, string>>) || []).slice();

  return (
    <div className="mx-auto max-w-6xl px-6 py-12">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Energy · Ontario · IESO</p>
      <div className="mt-3 flex flex-wrap items-end justify-between gap-6">
        <div>
          <h1 className="font-serif text-4xl text-ink">{product.name}</h1>
          <p className="mt-4 max-w-3xl text-muted leading-7">{product.description}</p>
        </div>
        <div className="flex gap-3">
          <a href={csvUrl} className="rounded-md border border-line px-4 py-2 text-sm">
            Download CSV
          </a>
          <a href={parquetUrl} className="rounded-md bg-teal px-4 py-2 text-sm text-paper">
            Download Parquet
          </a>
        </div>
      </div>

      <dl className="mt-10 grid gap-4 border-y border-line py-6 text-sm sm:grid-cols-2 lg:grid-cols-4">
        {[
          ["Jurisdiction", "Ontario"],
          ["Coverage", `${product.historical_start || "—"} → ${product.historical_end || "—"}`],
          ["Grain", product.grain],
          ["Frequency", "Hourly"],
          ["Update cadence", product.update_frequency],
          ["Sources", String(product.source_count)],
          ["Last update", product.last_refreshed_at ? String(product.last_refreshed_at).slice(0, 16).replace("T", " ") : "—"],
          ["Product maturity", product.product_maturity || "—"],
          ["Product coverage", product.product_coverage || "—"],
          ["Product health", product.product_health || "unknown"],
          ["Product family", product.product_family || "—"],
          ["Completeness", product.completeness_state || "—"],
          ["Source health", product.source_health || "—"],
          ["Pipeline health", product.pipeline_health || "—"],
          ["Quality origin", product.quality_origin || "—"],
          ["Version", product.version],
        ].map(([k, v]) => (
          <div key={k}>
            <dt className="text-muted">{k}</dt>
            <dd className="mt-1 text-ink">{v}</dd>
          </div>
        ))}
      </dl>

      <div className="mt-8 flex gap-6 overflow-x-auto border-b border-line">
        {TABS.map((item) => (
          <button
            key={item}
            onClick={() => setTab(item)}
            className={`-mb-px pb-3 text-sm ${
              tab === item ? "border-b-2 border-teal text-ink" : "text-muted"
            }`}
          >
            {item}
          </button>
        ))}
      </div>

      <div className="py-8">
        {tab === "Overview" && (
          <div className="grid gap-10">
            <p className="max-w-3xl leading-7 text-muted">
              Built from authoritative public energy data and transformed, validated and governed by
              Ask Bhalo. Published actuals are hourly Ontario and market demand.
            </p>
            {product.current_release_scope ? (
              <p className="max-w-3xl text-sm leading-6 text-muted">
                Published contract: {product.current_release_scope}
              </p>
            ) : null}
            <div className="grid gap-4 md:grid-cols-2">
              <article className="rounded-lg border border-line bg-white p-5 text-sm">
                <h3 className="font-serif text-xl">Source issues</h3>
                <p className="mt-2 text-muted">
                  {((health?.source_issues as unknown[]) || []).length
                    ? JSON.stringify(health?.source_issues)
                    : "No inherited publisher issues on the latest assessment."}
                </p>
              </article>
              <article className="rounded-lg border border-line bg-white p-5 text-sm">
                <h3 className="font-serif text-xl">Ask Bhalo processing issues</h3>
                <p className="mt-2 text-muted">
                  {((health?.bhalo_issues as unknown[]) || []).length
                    ? JSON.stringify(health?.bhalo_issues)
                    : "No Ask Bhalo processing failures on the latest assessment."}
                </p>
              </article>
            </div>
            <ChartBlock title="Recent Ontario demand" subtitle="Hourly MW, latest window">
              <MiniLine data={hourlyChrono} x="interval_start" y="ontario_demand_mw" />
            </ChartBlock>
            <ChartBlock title="Recent daily peak" subtitle="Maximum hourly Ontario demand by day">
              <MiniLine data={dailyRows} x="market_date" y="peak_demand_mw" />
            </ChartBlock>
            <ChartBlock title="Annual peak trend" subtitle="Maximum hourly Ontario demand by year">
              <MiniLine data={annualRows} x="year" y="peak_demand_mw" />
            </ChartBlock>
          </div>
        )}

        {tab === "Actual Demand" && (
          <div className="grid gap-10">
            <p className="max-w-3xl text-sm leading-6 text-muted">
              Historical hourly Ontario Demand remains the published actuals contract. Real-time Totals
              add a 5-minute grain and do not replace this series.
            </p>
            <ChartBlock title="Recent Ontario demand" subtitle="Hourly MW, latest window">
              <MiniLine data={hourlyChrono} x="interval_start" y="ontario_demand_mw" />
            </ChartBlock>
          </div>
        )}

        {tab === "Forecasts" && (
          <div className="grid gap-6">
            <p className="max-w-3xl text-sm leading-6 text-muted">
              Values are IESO Total Load at the forecast issue time, not Ontario Demand. Multiple
              Pre-dispatch runs for the same target hour are retained.
            </p>
            {forecasts.length === 0 ? (
              <p className="text-muted">No forecast observations captured yet.</p>
            ) : (
              <div className="overflow-x-auto rounded-lg border border-line bg-white">
                <table className="min-w-full text-left text-sm">
                  <thead className="border-b border-line text-muted">
                    <tr>
                      {["Stage", "Issued", "Target", "Horizon h", "MW"].map((h) => (
                        <th key={h} className="px-4 py-3 font-medium">{h}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {forecasts.slice(0, 48).map((row, idx) => (
                      <tr key={idx} className="border-b border-line/70">
                        <td className="px-4 py-2">{String(row.forecast_stage || row.forecast_type)}</td>
                        <td className="px-4 py-2">{String(row.forecast_issue_timestamp).slice(0, 19)}</td>
                        <td className="px-4 py-2">{String(row.target_timestamp || row.target_market_date)}</td>
                        <td className="px-4 py-2">{Number(row.forecast_horizon_hours).toFixed(1)}</td>
                        <td className="px-4 py-2">{Number(row.forecast_value_mw).toLocaleString()}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}

        {tab === "Forecast Performance" && (
          <div className="grid gap-6">
            <p className="max-w-3xl text-sm leading-6 text-muted">
              {(performance?.reason as string) ||
                "Governed forecast-error metrics publish only when the forecast measure is certified comparable to the actual."}
            </p>
            <p className="text-sm">Status: {String(performance?.status || "not_published")}</p>
            <div className="overflow-x-auto rounded-lg border border-line bg-white">
              <table className="min-w-full text-left text-sm">
                <thead className="border-b border-line text-muted">
                  <tr>
                    {["Type", "Horizon", "Forecast MW", "Actual Ontario Demand MW", "Comparability"].map((h) => (
                      <th key={h} className="px-4 py-3 font-medium">{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {(((performance?.overlay as Array<Record<string, unknown>>) || []).slice(0, 48)).map((row, idx) => (
                    <tr key={idx} className="border-b border-line/70">
                      <td className="px-4 py-2">{String(row.forecast_type)}</td>
                      <td className="px-4 py-2">{String(row.horizon_bucket)}</td>
                      <td className="px-4 py-2">{Number(row.forecast_value_mw).toLocaleString()}</td>
                      <td className="px-4 py-2">
                        {row.actual_ontario_demand_mw == null ? "—" : Number(row.actual_ontario_demand_mw).toLocaleString()}
                      </td>
                      <td className="px-4 py-2">{String(row.comparability_status)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {tab === "Data Assets" && (
          <div className="grid gap-6">
            {assets.length === 0 ? (
              <p className="text-muted">No curated assets registered.</p>
            ) : (
              assets.map((asset) => (
                <article key={asset.slug} className="rounded-lg border border-line bg-white p-6">
                  <div className="flex flex-wrap justify-between gap-3">
                    <h3 className="font-serif text-2xl">{asset.name}</h3>
                    <span className="text-xs uppercase tracking-wide text-muted">
                      {asset.measurement_type} · {asset.lifecycle || asset.status}
                      {asset.in_current_contract === "true" || asset.in_current_contract === true ? " · contract" : ""}
                    </span>
                  </div>
                  <p className="mt-3 text-sm leading-6 text-muted">{asset.description}</p>
                  <p className="mt-3 text-sm">Grain: {asset.grain}</p>
                </article>
              ))
            )}
            <div className="overflow-x-auto rounded-lg border border-line bg-white">
              <table className="min-w-full text-left text-sm">
                <thead className="border-b border-line text-muted">
                  <tr>
                    {["Market date", "HE", "Ontario MW", "Market MW", "UTC start", "Quality"].map((h) => (
                      <th key={h} className="px-4 py-3 font-medium">
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {hourlyRows.slice(0, 24).map((row) => (
                    <tr key={String(row.observation_id)} className="border-b border-line/70">
                      <td className="px-4 py-2">{String(row.market_date)}</td>
                      <td className="px-4 py-2">{String(row.hour_ending)}</td>
                      <td className="px-4 py-2">{Number(row.ontario_demand_mw).toLocaleString()}</td>
                      <td className="px-4 py-2">{Number(row.market_demand_mw).toLocaleString()}</td>
                      <td className="px-4 py-2">{String(row.interval_start_utc).slice(0, 19)}</td>
                      <td className="px-4 py-2 capitalize">{String(row.quality_status)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {tab === "Metrics" && (
          <div className="grid gap-6">
            {metrics.map((metric) => (
              <article key={metric.slug} className="rounded-lg border border-line bg-white p-6">
                <h3 className="font-serif text-2xl">{metric.display_name}</h3>
                <p className="mt-2 text-sm text-muted">
                  {metric.unit_symbol} · {metric.frequency} · {metric.measure_type}
                  {metric.certification_status ? ` · ${metric.certification_status}` : ""}
                  {metric.in_current_release === false || metric.in_current_release === "false" ? " · future/related" : ""}
                </p>
                <p className="mt-4 leading-7 text-ink">{metric.description}</p>
                <p className="mt-4 text-sm text-muted">{metric.methodology}</p>
              </article>
            ))}
          </div>
        )}

        {tab === "Sources" && (
          <div className="grid gap-4">
            {sources.map((row) => (
              <a
                key={row.slug}
                href={`/admin/sources/ieso/${row.slug}`}
                className="rounded-lg border border-line bg-white p-5 hover:border-teal"
              >
                <div className="flex justify-between gap-3">
                  <h3 className="font-serif text-xl">{row.name}</h3>
                  <span className="text-xs uppercase tracking-wide text-muted">
                    {row.role}
                    {row.dependency_lifecycle ? ` · ${row.dependency_lifecycle}` : ""}
                    {row.relationship_kind === "RELATED" ? " · related" : ""}
                    {row.required_for_current_release === "true" || row.required_for_current_release === true
                      ? " · required"
                      : " · not in current release"}
                  </span>
                </div>
                <p className="mt-2 text-sm text-muted">{row.description}</p>
              </a>
            ))}
          </div>
        )}

        {tab === "Quality" && (
          <div className="overflow-x-auto rounded-lg border border-line bg-white">
            <table className="min-w-full text-left text-sm">
              <thead className="border-b border-line text-muted">
                <tr>
                  {["Rule", "Dimension", "Severity", "Result", "Message"].map((h) => (
                    <th key={h} className="px-4 py-3 font-medium">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {qualityRows.map((row) => (
                  <tr key={row.rule_id} className="border-b border-line/70 align-top">
                    <td className="px-4 py-2">
                      {row.rule_id}
                      <div className="text-muted">{row.rule_name}</div>
                    </td>
                    <td className="px-4 py-2">{row.dimension}</td>
                    <td className="px-4 py-2">{row.severity}</td>
                    <td className="px-4 py-2 capitalize">{row.result}</td>
                    <td className="px-4 py-2 text-muted">{row.message}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {tab === "Lineage" && (
          <div>
            <p className="max-w-3xl text-muted">{String(lineage?.narrative || "")}</p>
            <ol className="mt-8 space-y-3">
              {lineageEdges.map((edge, index) => (
                <li key={`${edge.from_id}-${edge.to_id}-${index}`} className="rounded-md border border-line bg-white px-4 py-3 text-sm">
                  <span className="font-medium">{edge.from_id}</span>
                  <span className="mx-2 text-muted">{edge.relationship}</span>
                  <span className="font-medium">{edge.to_id}</span>
                </li>
              ))}
            </ol>
            {lineageNodes.length === 0 ? <p className="mt-4 text-muted">Lineage will appear after the first successful ingestion.</p> : null}
          </div>
        )}

        {tab === "Dictionary" && (
          <div className="overflow-x-auto rounded-lg border border-line bg-white">
            <table className="min-w-full text-left text-sm">
              <thead className="border-b border-line text-muted">
                <tr>
                  {["Source field", "Canonical", "Unit", "Grain", "Canonical definition"].map((h) => (
                    <th key={h} className="px-4 py-3 font-medium">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {dictionary.map((row) => (
                  <tr key={row.canonical_field_name} className="border-b border-line/70 align-top">
                    <td className="px-4 py-2">{row.source_field_name}</td>
                    <td className="px-4 py-2">{row.canonical_field_name}</td>
                    <td className="px-4 py-2">{row.unit || "—"}</td>
                    <td className="px-4 py-2">{row.grain}</td>
                    <td className="px-4 py-2 text-muted">{row.canonical_definition}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {tab === "Documentation" && (
          <div className="prose-sm max-w-3xl space-y-4 text-muted">
            <p>
              Contract path: <code className="text-ink">{product.slug}</code>. Full documents live in
              the repository under <code>docs/data-products/ontario-electricity-demand/</code>.
            </p>
            <p>
              Time convention: IESO hour-ending 1–24 is interpreted as Eastern Standard Time (UTC−5)
              year-round. Intervals are one hour. Energy-equivalent MWh is hourly MW × 1 hour.
            </p>
            <p>Schema fields: {JSON.stringify((schema as { schema?: { fields?: unknown[] } })?.schema?.fields?.length || 0)} documented attributes on the hourly grain.</p>
          </div>
        )}

        {tab === "API" && (
          <div className="space-y-4 text-sm">
            <p className="text-muted">Finished Ask Bhalo product API. Identify with X-API-Key or Authorization: Bearer.</p>
            <pre className="overflow-x-auto rounded-lg bg-ink p-4 text-paper">
{`GET /api/v1/products/${product.slug}
GET /api/v1/products/${product.slug}/data
GET /api/v1/products/${product.slug}/data?granularity=daily&fields=date,average_demand_mw,peak_demand_mw
GET /api/v1/products/${product.slug}/download?format=csv
GET /api/v1/products/${product.slug}/download?format=parquet`}
            </pre>
          </div>
        )}
      </div>
    </div>
  );
}

function ChartBlock({ title, subtitle, children }: { title: string; subtitle: string; children: React.ReactNode }) {
  return (
    <section>
      <h2 className="font-serif text-2xl">{title}</h2>
      <p className="mt-1 text-sm text-muted">{subtitle}</p>
      <div className="mt-4 h-64 rounded-lg border border-line bg-white p-4">{children}</div>
    </section>
  );
}

function MiniLine({
  data,
  x,
  y,
}: {
  data: Array<Record<string, unknown>>;
  x: string;
  y: string;
}) {
  if (!data.length) {
    return <div className="flex h-full items-center text-sm text-muted">No observations yet.</div>;
  }
  const series = data.map((row) => ({
    x: String(row[x]).slice(0, 16),
    y: Number(row[y]),
  }));
  return (
    <ResponsiveContainer width="100%" height="100%">
      <LineChart data={series}>
        <CartesianGrid stroke="#E8E2D8" strokeDasharray="3 3" />
        <XAxis dataKey="x" tick={{ fontSize: 11 }} minTickGap={24} />
        <YAxis tick={{ fontSize: 11 }} width={56} />
        <Tooltip />
        <Line type="monotone" dataKey="y" stroke="#1F4E46" dot={false} strokeWidth={1.6} />
      </LineChart>
    </ResponsiveContainer>
  );
}
