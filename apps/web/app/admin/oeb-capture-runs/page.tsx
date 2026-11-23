import Link from "next/link";
import { AdminErrorBanner } from "@/components/admin-error-banner";
import { adminApiGet } from "@/lib/api";

export default async function OebCaptureRunsPage() {
  let snapshot: Record<string, unknown> = {};
  let error: unknown = null;
  try {
    snapshot = await adminApiGet<Record<string, unknown>>("/internal/v1/admin/oeb-productization");
  } catch (exc) {
    error = exc;
  }
  const captures = (snapshot.capture_runs as Array<Record<string, unknown>>) || [];
  const backfill = (snapshot.backfill as Array<Record<string, unknown>>) || [];
  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Admin · OEB Wave 1</p>
      <h1 className="mt-3 font-serif text-4xl">OEB Capture Runs</h1>
      <p className="mt-3 max-w-3xl text-muted">RRR capture attempts. SHA reuse skips identical bytes. Republications keep separate versions.</p>
      <AdminErrorBanner error={error} />
      <section className="mt-10 overflow-x-auto rounded-lg border border-line bg-white">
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
      </section>
      <section className="mt-12">
        <h2 className="font-serif text-2xl">Backfill</h2>
        <div className="mt-6 overflow-x-auto rounded-lg border border-line bg-white">
          <table className="min-w-full text-left text-sm">
            <thead className="border-b border-line text-muted">
              <tr>{["Adapter", "Discovered", "Completed", "Status"].map((h) => <th key={h} className="px-3 py-2 font-medium">{h}</th>)}</tr>
            </thead>
            <tbody>
              {backfill.length === 0 ? (
                <tr><td className="px-3 py-6 text-muted" colSpan={4}>No backfill recorded.</td></tr>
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
        <p className="mt-4 text-sm"><Link href="/admin/capture-runs" className="text-teal hover:underline">All Capture Runs</Link></p>
      </section>
    </div>
  );
}
