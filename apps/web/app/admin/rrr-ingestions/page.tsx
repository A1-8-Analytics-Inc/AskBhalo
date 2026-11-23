import Link from "next/link";
import { AdminErrorBanner } from "@/components/admin-error-banner";
import { adminApiGet } from "@/lib/api";

export default async function RrrIngestionsPage() {
  let snapshot: Record<string, unknown> = {};
  let error: unknown = null;
  try {
    snapshot = await adminApiGet<Record<string, unknown>>("/internal/v1/admin/oeb-productization");
  } catch (exc) {
    error = exc;
  }
  const backfill = (snapshot.backfill as Array<Record<string, unknown>>) || [];
  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Admin · OEB Wave 1</p>
      <h1 className="mt-3 font-serif text-4xl">RRR Ingestions</h1>
      <p className="mt-3 max-w-3xl text-muted">
        Wave 1 families: RRR 2.1.2, 2.1.5.4, 2.1.5.5, 2.1.4.2, 2.1.4.1. Failed-only retry; no restart from zero.
      </p>
      <AdminErrorBanner error={error} />
      <dl className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-3 text-sm">
        <div><dt className="text-muted">Standardized observations</dt><dd className="mt-1 font-serif text-2xl">{String(snapshot.standardized_rows ?? "—")}</dd></div>
        <div><dt className="text-muted">Reporting years</dt><dd className="mt-1 font-serif text-2xl">{Array.isArray(snapshot.reporting_years) ? (snapshot.reporting_years as number[]).join(", ") : "—"}</dd></div>
        <div><dt className="text-muted">Verified mappings</dt><dd className="mt-1 font-serif text-2xl">{String(snapshot.verified_mappings ?? "—")} / {String(snapshot.mapping_count ?? "—")}</dd></div>
      </dl>
      <div className="mt-10 overflow-x-auto rounded-lg border border-line bg-white">
        <table className="min-w-full text-left text-sm">
          <thead className="border-b border-line text-muted">
            <tr>{["Adapter", "Discovered", "Completed", "Status"].map((h) => <th key={h} className="px-3 py-2 font-medium">{h}</th>)}</tr>
          </thead>
          <tbody>
            {backfill.length === 0 ? (
              <tr><td className="px-3 py-6 text-muted" colSpan={4}>No RRR ingestions yet.</td></tr>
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
      <p className="mt-4 text-sm"><Link href="/admin/ingestions" className="text-teal hover:underline">All Ingestions</Link></p>
    </div>
  );
}
