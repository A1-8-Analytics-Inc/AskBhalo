import { AdminErrorBanner } from "@/components/admin-error-banner";
import { adminApiGet } from "@/lib/api";

function fmt(value: unknown): string {
  if (!value) return "—";
  return String(value).slice(0, 19).replace("T", " ");
}

export default async function IngestionsPage() {
  let rows: Array<Record<string, unknown>> = [];
  let total = 0;
  let error: unknown = null;
  try {
    const payload = await adminApiGet<{ data: Array<Record<string, unknown>>; total?: number }>(
      "/internal/v1/ingestions",
    );
    rows = payload.data;
    total = payload.total ?? rows.length;
  } catch (exc) {
    error = exc;
    rows = [];
  }
  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Admin · Ingestion</p>
      <h1 className="mt-3 font-serif text-4xl">Ingestions</h1>
      <p className="mt-3 max-w-3xl text-muted">
        Source ingestions, record counts, and quality origin for operators. Not a customer surface.
      </p>
      <AdminErrorBanner error={error} />
      {error ? null : (
        <p className="mt-4 text-sm text-muted">{total} ingestion run{total === 1 ? "" : "s"} recorded.</p>
      )}
      <div className="mt-8 overflow-x-auto rounded-lg border border-line bg-white">
        <table className="min-w-full text-left text-sm">
          <thead className="border-b border-line text-muted">
            <tr>
              {[
                "Dataset",
                "Source artifact",
                "Ingestion time",
                "Status",
                "Parsed",
                "Standardized",
                "Rejected",
                "Published",
              ].map((h) => (
                <th key={h} className="px-4 py-3 font-medium">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {error ? (
              <tr><td className="px-4 py-6 text-muted" colSpan={8}>Ingestions could not be loaded.</td></tr>
            ) : rows.length === 0 ? (
              <tr><td className="px-4 py-6 text-muted" colSpan={8}>No ingestions recorded.</td></tr>
            ) : (
              rows.map((row) => (
                <tr key={String(row.id)} className="border-b border-line/70">
                  <td className="px-4 py-2">{String(row.dataset || "—")}</td>
                  <td className="px-4 py-2">{String(row.source_file_name || "—")}</td>
                  <td className="px-4 py-2">{fmt(row.started_at)}</td>
                  <td className="px-4 py-2">{String(row.status)}</td>
                  <td className="px-4 py-2">{String(row.source_records_parsed ?? "—")}</td>
                  <td className="px-4 py-2">{String(row.source_records_standardized ?? "—")}</td>
                  <td className="px-4 py-2">{String(row.source_records_quality_rejected ?? "—")}</td>
                  <td className="px-4 py-2">{String(row.source_records_published ?? row.records_published ?? "—")}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
