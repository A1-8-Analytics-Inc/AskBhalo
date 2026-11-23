import { adminApiGet } from "@/lib/api";

export default async function QualityPage() {
  let payload: Record<string, unknown> | null = null;
  try {
    payload = await adminApiGet<Record<string, unknown>>("/internal/v1/governance/quality");
  } catch {
    payload = null;
  }
  const products = (payload?.products as Array<Record<string, string>>) || [];
  const results = (payload?.results as Array<Record<string, string>>) || [];
  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Governance · Quality</p>
      <h1 className="mt-3 font-serif text-4xl">Quality</h1>
      <p className="mt-3 max-w-3xl text-muted">
        Quality exists at source, curated-dataset, and product levels. Product health is operational trust
        for the published contract. Planned forecast and related-family assets do not make a product unhealthy.
      </p>
      <div className="mt-8 grid gap-4 md:grid-cols-2">
        {products.map((row) => (
          <article key={row.slug} className="rounded-lg border border-line bg-white p-6">
            <h2 className="font-serif text-2xl">{row.name}</h2>
            <p className="mt-2 text-sm uppercase tracking-wide text-muted">{row.product_health}</p>
          </article>
        ))}
      </div>
      <div className="mt-10 overflow-x-auto rounded-lg border border-line bg-white">
        <table className="min-w-full text-left text-sm">
          <thead className="border-b border-line text-muted">
            <tr>
              {["Rule", "Dimension", "Severity", "Result", "Message"].map((h) => (
                <th key={h} className="px-4 py-3 font-medium">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {results.map((row) => (
              <tr key={row.rule_id} className="border-b border-line/70 align-top">
                <td className="px-4 py-2">
                  {row.rule_id}
                  <div className="text-muted">{row.rule_name}</div>
                </td>
                <td className="px-4 py-2">{row.dimension}</td>
                <td className="px-4 py-2">{row.severity}</td>
                <td className="px-4 py-2">{row.result}</td>
                <td className="px-4 py-2 text-muted">{row.message}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
