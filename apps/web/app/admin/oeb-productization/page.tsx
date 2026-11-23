import Link from "next/link";
import { AdminErrorBanner } from "@/components/admin-error-banner";
import { adminApiGet } from "@/lib/api";

function flag(value: unknown) {
  return value ? "yes" : "no";
}

async function loadSnapshot() {
  try {
    return { snapshot: await adminApiGet<Record<string, unknown>>("/internal/v1/admin/oeb-productization"), error: null };
  } catch (exc) {
    return { snapshot: {}, error: exc };
  }
}

export default async function OebProductizationPage() {
  const { snapshot, error } = await loadSnapshot();
  const products = (snapshot.products as Array<Record<string, unknown>>) || [];
  const backfill = (snapshot.backfill as Array<Record<string, unknown>>) || [];
  const captures = (snapshot.capture_runs as Array<Record<string, unknown>>) || [];

  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Admin · OEB Wave 1</p>
      <h1 className="mt-3 font-serif text-4xl">OEB Productization</h1>
      <p className="mt-3 max-w-3xl text-muted">
        Commercial SKUs under Ontario Electricity Distributor Intelligence. Raw RRR files and the OEB catalog remain internal.
        Capture still appears under Capture Runs and Ingestions.
      </p>
      <AdminErrorBanner error={error} />

      <section className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {[
          ["Standardized rows", snapshot.standardized_rows],
          ["Profile rows", snapshot.profile_rows],
          ["Customer/connection", snapshot.customer_rows],
          ["Demand/consumption", snapshot.demand_rows],
          ["Reliability", snapshot.reliability_rows],
          ["Service quality", snapshot.service_quality_rows],
          ["Benchmark", snapshot.benchmark_rows],
          ["Matched orgs", snapshot.matched_resolutions],
          ["Unmatched orgs", snapshot.unmatched_resolutions],
          ["Org match %", snapshot.organization_match_pct],
          ["Blank-to-zero values", snapshot.blank_to_zero_values],
          ["Reporting years", Array.isArray(snapshot.reporting_years) ? (snapshot.reporting_years as number[]).join(", ") : "—"],
        ].map(([label, value]) => (
          <div key={String(label)} className="rounded-lg border border-line bg-white p-5">
            <p className="text-xs uppercase tracking-wide text-muted">{label}</p>
            <p className="mt-2 font-serif text-2xl">{String(value ?? "—")}</p>
          </div>
        ))}
      </section>

      <section className="mt-12">
        <h2 className="font-serif text-2xl">Product certification</h2>
        <div className="mt-6 overflow-x-auto rounded-lg border border-line bg-white">
          <table className="min-w-full text-left text-sm">
            <thead className="border-b border-line text-muted">
              <tr>
                {["#", "Product", "Lifecycle", "Delivery", "Data", "API", "Download", "Quality", "History"].map((h) => (
                  <th key={h} className="px-3 py-2 font-medium">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {products.length === 0 ? (
                <tr><td className="px-3 py-6 text-muted" colSpan={9}>No OEB products loaded.</td></tr>
              ) : products.map((row) => (
                <tr key={String(row.slug)} className="border-b border-line/70 align-top">
                  <td className="px-3 py-2">{String(row.product_code)}</td>
                  <td className="px-3 py-2">
                    <Link href={`/admin/products/${row.slug}`} className="text-teal hover:underline">{String(row.name)}</Link>
                  </td>
                  <td className="px-3 py-2">{String(row.lifecycle)}</td>
                  <td className="px-3 py-2">{String(row.delivery_status)}</td>
                  <td className="px-3 py-2">{flag(row.data_available)}</td>
                  <td className="px-3 py-2">{flag(row.api_available)}</td>
                  <td className="px-3 py-2">{flag(row.download_available)}</td>
                  <td className="px-3 py-2">{String(row.quality || "—")}</td>
                  <td className="px-3 py-2">{String(row.history || "—")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="mt-12">
        <h2 className="font-serif text-2xl">RRR capture runs</h2>
        <div className="mt-6 overflow-x-auto rounded-lg border border-line bg-white">
          <table className="min-w-full text-left text-sm">
            <thead className="border-b border-line text-muted">
              <tr>{["Adapter", "Status", "Lifecycle", "Reason"].map((h) => <th key={h} className="px-3 py-2 font-medium">{h}</th>)}</tr>
            </thead>
            <tbody>
              {captures.length === 0 ? (
                <tr><td className="px-3 py-6 text-muted" colSpan={4}>No OEB capture runs recorded.</td></tr>
              ) : captures.map((row, index) => (
                <tr key={index} className="border-b border-line/70">
                  <td className="px-3 py-2">{String(row.adapter_key)}</td>
                  <td className="px-3 py-2">{String(row.status)}</td>
                  <td className="px-3 py-2">{String(row.lifecycle || "—")}</td>
                  <td className="px-3 py-2">{String(row.interruption_reason || "—")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="mt-12">
        <h2 className="font-serif text-2xl">Backfill progress</h2>
        <div className="mt-6 overflow-x-auto rounded-lg border border-line bg-white">
          <table className="min-w-full text-left text-sm">
            <thead className="border-b border-line text-muted">
              <tr>{["Adapter", "Discovered", "Completed", "Status"].map((h) => <th key={h} className="px-3 py-2 font-medium">{h}</th>)}</tr>
            </thead>
            <tbody>
              {backfill.length === 0 ? (
                <tr><td className="px-3 py-6 text-muted" colSpan={4}>No OEB backfill recorded yet.</td></tr>
              ) : backfill.map((row) => (
                <tr key={String(row.adapter_key)} className="border-b border-line/70">
                  <td className="px-3 py-2">{String(row.adapter_key)}</td>
                  <td className="px-3 py-2">{String(row.files_discovered)}</td>
                  <td className="px-3 py-2">{String(row.files_completed)}</td>
                  <td className="px-3 py-2">{String(row.status)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="mt-4 flex flex-wrap gap-4 text-sm">
          <Link href="/admin/oeb-capture-runs" className="text-teal hover:underline">OEB Capture Runs</Link>
          <Link href="/admin/sources/oeb" className="text-teal hover:underline">OEB Catalog</Link>
          <Link href="/admin/master-data/resolution" className="text-teal hover:underline">Resolution Queue</Link>
        </div>
      </section>
    </div>
  );
}
