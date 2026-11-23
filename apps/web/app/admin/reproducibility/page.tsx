import { adminApiGet } from "@/lib/api";

export default async function ReproducibilityPage() {
  let products: Array<Record<string, unknown>> = [];
  try {
    const payload = await adminApiGet<{ products: Array<Record<string, unknown>> }>("/internal/v1/portfolio/reproducibility");
    products = payload.products;
  } catch {
    products = [];
  }
  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Admin · Reproducibility matrix</p>
      <h1 className="mt-3 font-serif text-4xl">Reproducibility matrix</h1>
      <div className="mt-8 overflow-x-auto rounded-lg border border-line bg-white">
        <table className="min-w-full text-left text-sm">
          <thead className="border-b border-line text-muted">
            <tr>{["Product", "Status", "Public", "Settlement"].map((h) => <th key={h} className="px-3 py-2 font-medium">{h}</th>)}</tr>
          </thead>
          <tbody>
            {products.map((row) => (
              <tr key={String(row.product)} className="border-b border-line/70">
                <td className="px-3 py-2">{String(row.product)}</td>
                <td className="px-3 py-2">{String(row.status)}</td>
                <td className="px-3 py-2">{String(row.commercial_reproducibility)}</td>
                <td className="px-3 py-2">{String(row.settlement_reproducibility)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
