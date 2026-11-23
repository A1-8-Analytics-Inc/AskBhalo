import { AdminErrorBanner } from "@/components/admin-error-banner";
import { adminApiGet } from "@/lib/api";

function fmt(value: unknown): string {
  if (!value) return "—";
  return String(value).slice(0, 19).replace("T", " ");
}

export default async function CaptureRunsPage() {
  let rows: Array<Record<string, unknown>> = [];
  let lastSuccess: Record<string, unknown> | null = null;
  let error: unknown = null;
  try {
    const payload = await adminApiGet<{
      data: Array<Record<string, unknown>>;
      last_successful_capture: Record<string, unknown> | null;
    }>("/internal/v1/capture-runs");
    rows = payload.data;
    lastSuccess = payload.last_successful_capture;
  } catch (exc) {
    error = exc;
    rows = [];
  }
  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Admin · Capture</p>
      <h1 className="mt-3 font-serif text-4xl">Capture runs</h1>
      <p className="mt-3 max-w-3xl text-muted">
        Operational record of listing, retrieve, and ingest attempts. Not a customer surface.
      </p>
      <AdminErrorBanner error={error} />
      {lastSuccess ? (
        <p className="mt-6 text-sm text-muted">
          Last successful capture: {fmt(lastSuccess.completed_at || lastSuccess.attempted_at)} ·{" "}
          {String(lastSuccess.source || lastSuccess.adapter_key)} · {String(lastSuccess.status)}
        </p>
      ) : null}
      <div className="mt-8 overflow-x-auto rounded-lg border border-line bg-white">
        <table className="min-w-full text-left text-sm">
          <thead className="border-b border-line text-muted">
            <tr>
              {[
                "Source",
                "Start",
                "End",
                "Status",
                "Lifecycle",
                "Discovered",
                "New",
                "Known",
                "Reused",
                "Changed",
                "Versions",
                "Failures",
                "Interruption",
              ].map((h) => (
                <th key={h} className="px-4 py-3 font-medium">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {error ? (
              <tr><td className="px-4 py-6 text-muted" colSpan={13}>Capture runs could not be loaded.</td></tr>
            ) : rows.length === 0 ? (
              <tr><td className="px-4 py-6 text-muted" colSpan={13}>No capture runs recorded.</td></tr>
            ) : (
              rows.map((row) => (
                <tr key={String(row.id)} className="border-b border-line/70">
                  <td className="px-4 py-2">{String(row.source || row.adapter_key)}</td>
                  <td className="px-4 py-2">{fmt(row.attempted_at)}</td>
                  <td className="px-4 py-2">{fmt(row.completed_at)}</td>
                  <td className="px-4 py-2">{String(row.status)}</td>
                  <td className="px-4 py-2">{String(row.lifecycle || "—")}</td>
                  <td className="px-4 py-2">{String(row.files_discovered)}</td>
                  <td className="px-4 py-2">{String(row.new_files)}</td>
                  <td className="px-4 py-2">{String(row.known_files)}</td>
                  <td className="px-4 py-2">{String(row.reused_artifacts ?? "—")}</td>
                  <td className="px-4 py-2">{String(row.changed_files)}</td>
                  <td className="px-4 py-2">{String(row.versions_captured)}</td>
                  <td className="px-4 py-2">{String(row.ingest_failed)}</td>
                  <td className="px-4 py-2">{String(row.interruption_reason || "—")}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
