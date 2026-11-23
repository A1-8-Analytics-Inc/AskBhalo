import Link from "next/link";
import { AdminErrorBanner } from "@/components/admin-error-banner";
import { adminApiGet } from "@/lib/api";

function flag(value: unknown) {
  return value ? "yes" : "no";
}

export default async function TrackB1AdminPage() {
  let snapshot: Record<string, unknown> = {};
  let error: unknown = null;
  try {
    snapshot = await adminApiGet<Record<string, unknown>>("/internal/v1/admin/track-b1");
  } catch (exc) {
    error = exc;
    snapshot = {};
  }
  const products = (snapshot.products as Array<Record<string, unknown>>) || [];
  const backfill = (snapshot.backfill as Array<Record<string, unknown>>) || [];
  const interrupted = (snapshot.orphaned_or_interrupted_runs as Array<Record<string, unknown>>) || [];

  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Admin · Track B1</p>
      <h1 className="mt-3 font-serif text-4xl">Transmission & Interties</h1>
      <p className="mt-3 max-w-3xl text-muted">
        Operational visibility for Products 27–30. Capture still appears under Capture Runs and Ingestions.
        Interrupted runs from a host restart are shown as INTERRUPTED/PARTIAL, never as a live worker.
      </p>
      <AdminErrorBanner error={error} />

      <section className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {[
          ["All-in-service rows", snapshot.all_in_service_rows],
          ["D0–2 outage rows", snapshot.outage_d0_2_rows],
          ["D3–34 outage rows", snapshot.outage_d3_34_rows],
          ["Product 28 rows", snapshot.product_28_rows],
          ["Intertie schedules", snapshot.intertie_schedule_rows],
          ["Intertie flows", snapshot.intertie_flow_rows],
          ["RT limits", snapshot.intertie_limit_rows],
          ["TRA auction rows", snapshot.tra_auction_rows],
          ["TRA TTC rows", snapshot.tra_ttc_rows],
          ["DA intertie LMP", snapshot.da_intertie_lmp_rows],
          ["Tariff peak hours", snapshot.ttdc_rows],
          ["Direction contract", snapshot.direction_verification],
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
              {error ? (
                <tr><td className="px-3 py-6 text-muted" colSpan={9}>Track B1 products could not be loaded.</td></tr>
              ) : products.length === 0 ? (
                <tr><td className="px-3 py-6 text-muted" colSpan={9}>No Track B1 products loaded.</td></tr>
              ) : (
                products.map((row) => (
                  <tr key={String(row.slug)} className="border-b border-line/70 align-top">
                    <td className="px-3 py-2">{String(row.product_code)}</td>
                    <td className="px-3 py-2">
                      <Link href={`/admin/products/${row.slug}`} className="text-teal hover:underline">
                        {String(row.name)}
                      </Link>
                    </td>
                    <td className="px-3 py-2">{String(row.lifecycle)}</td>
                    <td className="px-3 py-2">{String(row.delivery_status)}</td>
                    <td className="px-3 py-2">{flag(row.data_available)}</td>
                    <td className="px-3 py-2">{flag(row.api_available)}</td>
                    <td className="px-3 py-2">{flag(row.download_available)}</td>
                    <td className="px-3 py-2">{String(row.quality_status || "—")}</td>
                    <td className="px-3 py-2">{String(row.history || "—")}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>

      <section className="mt-12">
        <h2 className="font-serif text-2xl">B1 capture runs</h2>
        <p className="mt-2 text-sm text-muted">
          Host-restart orphans are finalized to INTERRUPTED or PARTIAL with SYSTEM_RESTART. They are not RUNNING.
        </p>
        <div className="mt-6 overflow-x-auto rounded-lg border border-line bg-white">
          <table className="min-w-full text-left text-sm">
            <thead className="border-b border-line text-muted">
              <tr>
                {["Adapter", "Status", "Lifecycle", "Reason", "Success", "Failed"].map((h) => (
                  <th key={h} className="px-3 py-2 font-medium">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {interrupted.length === 0 ? (
                <tr><td className="px-3 py-6 text-muted" colSpan={6}>No Track B1 capture runs recorded.</td></tr>
              ) : (
                interrupted.map((row) => (
                  <tr key={String(row.id)} className="border-b border-line/70">
                    <td className="px-3 py-2">{String(row.adapter_key)}</td>
                    <td className="px-3 py-2">{String(row.status)}</td>
                    <td className="px-3 py-2">{String(row.lifecycle || "—")}</td>
                    <td className="px-3 py-2">{String(row.interruption_reason || "—")}</td>
                    <td className="px-3 py-2">{String(row.ingest_success)}</td>
                    <td className="px-3 py-2">{String(row.ingest_failed)}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>

      <section className="mt-12">
        <h2 className="font-serif text-2xl">Backfill progress</h2>
        <p className="mt-2 text-sm text-muted">Resumable capture counters. Identical artifacts are not redownloaded.</p>
        <div className="mt-6 overflow-x-auto rounded-lg border border-line bg-white">
          <table className="min-w-full text-left text-sm">
            <thead className="border-b border-line text-muted">
              <tr>
                {["Adapter", "Discovered", "Known", "Failed", "Parsed", "Records", "Earliest", "Latest", "Remaining"].map((h) => (
                  <th key={h} className="px-3 py-2 font-medium">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {error ? (
                <tr><td className="px-3 py-6 text-muted" colSpan={9}>Backfill progress could not be loaded.</td></tr>
              ) : backfill.length === 0 ? (
                <tr><td className="px-3 py-6 text-muted" colSpan={9}>No Track B1 backfill recorded yet.</td></tr>
              ) : (
                backfill.map((row) => (
                  <tr key={String(row.adapter_key)} className="border-b border-line/70">
                    <td className="px-3 py-2">{String(row.adapter_key)}</td>
                    <td className="px-3 py-2">{String(row.files_discovered)}</td>
                    <td className="px-3 py-2">{String(row.files_known)}</td>
                    <td className="px-3 py-2">{String(row.files_failed)}</td>
                    <td className="px-3 py-2">{String(row.files_parsed)}</td>
                    <td className="px-3 py-2">{String(row.records_published ?? row.records_parsed)}</td>
                    <td className="px-3 py-2">{String(row.earliest_period || "—")}</td>
                    <td className="px-3 py-2">{String(row.latest_period || "—")}</td>
                    <td className="px-3 py-2">{String(row.remaining_periods ?? "—")}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
        <div className="mt-4 flex gap-4 text-sm">
          <Link href="/admin/capture-runs" className="text-teal hover:underline">Capture Runs</Link>
          <Link href="/admin/ingestions" className="text-teal hover:underline">Ingestions</Link>
          <Link href="/admin/track-a" className="text-teal hover:underline">Demand & Adequacy</Link>
        </div>
      </section>
    </div>
  );
}
