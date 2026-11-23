import { adminApiGet } from "@/lib/api";

function flag(value: unknown) {
  return value ? "yes" : "no";
}

export default async function ConsumerProductsPage() {
  let rows: Array<Record<string, unknown>> = [];
  try {
    const payload = await adminApiGet<{ data: Array<Record<string, unknown>> }>("/internal/v1/portfolio/consumer-products");
    rows = payload.data;
  } catch {
    rows = [];
  }
  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Admin · Consumer products</p>
      <h1 className="mt-3 font-serif text-4xl">Consumer products</h1>
      <p className="mt-3 max-w-3xl text-muted">
        IESO analytical products. Catalogue visibility is not data availability. Track A Demand & Adequacy
        products promote independently when source and quality gates pass.
      </p>
      <div className="mt-8 overflow-x-auto rounded-lg border border-line bg-white">
        <table className="min-w-full text-left text-sm">
          <thead className="border-b border-line text-muted">
            <tr>
              {[
                "#",
                "Name",
                "Lifecycle",
                "Delivery",
                "Visible",
                "Data",
                "API",
                "Download",
                "Priority",
                "P",
                "E",
                "D",
                "M",
                "Readiness",
                "Canonical deps",
                "Source deps",
                "Missing sources",
                "Blocked reason",
              ].map((h) => (
                <th key={h} className="px-3 py-2 font-medium">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={String(row.product_id)} className="border-b border-line/70 align-top">
                <td className="px-3 py-2">{String(row.product_code)}</td>
                <td className="px-3 py-2">{String(row.name)}</td>
                <td className="px-3 py-2">{String(row.lifecycle || row.status)}</td>
                <td className="px-3 py-2">{String(row.delivery_status || "—")}</td>
                <td className="px-3 py-2">{flag(row.commercial_visible)}</td>
                <td className="px-3 py-2">{flag(row.data_available)}</td>
                <td className="px-3 py-2">{flag(row.api_available)}</td>
                <td className="px-3 py-2">{flag(row.download_available)}</td>
                <td className="px-3 py-2">{String(row.commercial_priority)}</td>
                <td className="px-3 py-2">{String(row.published_count ?? "—")}</td>
                <td className="px-3 py-2">{String(row.equation_count ?? "—")}</td>
                <td className="px-3 py-2">{String(row.derived_count ?? "—")}</td>
                <td className="px-3 py-2">{String(row.modelled_count ?? "0")}</td>
                <td className="px-3 py-2">{String(row.commercial_readiness || "—")}</td>
                <td className="px-3 py-2">{String(row.canonical_dependencies || row.canonical_products)}</td>
                <td className="px-3 py-2">{String(row.source_dependencies || row.source_families || "—")}</td>
                <td className="px-3 py-2">{String(row.missing_source_dependencies || row.missing_sources)}</td>
                <td className="px-3 py-2">{String(row.blocked_reason || "—")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
