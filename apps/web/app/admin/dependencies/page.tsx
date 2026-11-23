import { adminApiGet } from "@/lib/api";

export default async function DependenciesPage() {
  let rows: Array<Record<string, unknown>> = [];
  try {
    const payload = await adminApiGet<{ data: Array<Record<string, unknown>> }>("/internal/v1/portfolio/dependencies");
    rows = payload.data;
  } catch {
    rows = [];
  }
  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Admin · Product dependency matrix</p>
      <h1 className="mt-3 font-serif text-4xl">Product dependency matrix</h1>
      <div className="mt-8 overflow-x-auto rounded-lg border border-line bg-white">
        <table className="min-w-full text-left text-sm">
          <thead className="border-b border-line text-muted">
            <tr>{["Product", "Canonical", "Sources", "Missing", "Coverage", "Status"].map((h) => <th key={h} className="px-3 py-2 font-medium">{h}</th>)}</tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={String(row.product)} className="border-b border-line/70">
                <td className="px-3 py-2">{String(row.product)}</td>
                <td className="px-3 py-2">{String(row.canonical_products)}</td>
                <td className="px-3 py-2">{String(row.source_families)}</td>
                <td className="px-3 py-2">{String(row.missing_sources)}</td>
                <td className="px-3 py-2">{String(row.existing_coverage)}</td>
                <td className="px-3 py-2">{String(row.status)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
