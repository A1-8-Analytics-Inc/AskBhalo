import { adminApiGet } from "@/lib/api";

export default async function FormulasPage() {
  let rows: Array<Record<string, unknown>> = [];
  try {
    const payload = await adminApiGet<{ data: Array<Record<string, unknown>> }>("/internal/v1/portfolio/formulas");
    rows = payload.data;
  } catch {
    rows = [];
  }
  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Admin · Metric formula registry</p>
      <h1 className="mt-3 font-serif text-4xl">Metric formulas</h1>
      <div className="mt-8 overflow-x-auto rounded-lg border border-line bg-white">
        <table className="min-w-full text-left text-sm">
          <thead className="border-b border-line text-muted">
            <tr>{["Metric", "Class", "Version", "Formula", "Owner"].map((h) => <th key={h} className="px-3 py-2 font-medium">{h}</th>)}</tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={`${row.metric}-${row.formula_version}`} className="border-b border-line/70">
                <td className="px-3 py-2 font-mono text-xs">{String(row.metric)}</td>
                <td className="px-3 py-2">{String(row.classification)}</td>
                <td className="px-3 py-2">{String(row.formula_version)}</td>
                <td className="px-3 py-2">{String(row.formula)}</td>
                <td className="px-3 py-2">{String(row.methodology_owner)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
