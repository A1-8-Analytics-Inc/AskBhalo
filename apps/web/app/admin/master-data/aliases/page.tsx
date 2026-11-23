import { adminApiGet } from "@/lib/api";

export default async function AliasesPage() {
  let rows: Array<Record<string, unknown>> = [];
  try {
    const payload = await adminApiGet<{ data: Array<Record<string, unknown>> }>("/internal/v1/master-data/aliases");
    rows = payload.data;
  } catch {
    rows = [];
  }
  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Admin · Master Data</p>
      <h1 className="mt-3 font-serif text-4xl">Utility aliases</h1>
      <div className="mt-8 overflow-x-auto rounded-lg border border-line bg-white">
        <table className="min-w-full text-left text-sm">
          <thead className="border-b border-line text-muted">
            <tr>
              {["Alias", "Type", "Canonical utility", "Publisher", "Status"].map((h) => (
                <th key={h} className="px-4 py-3 font-medium">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={`${row.alias}-${row.alias_type}-${row.canonical_id}`} className="border-b border-line/70">
                <td className="px-4 py-2">{String(row.alias)}</td>
                <td className="px-4 py-2">{String(row.alias_type)}</td>
                <td className="px-4 py-2">{String(row.organization)}</td>
                <td className="px-4 py-2">{String(row.source_publisher)}</td>
                <td className="px-4 py-2">{String(row.status)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
