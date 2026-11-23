import Link from "next/link";
import { adminApiGet } from "@/lib/api";

type CommercialRow = Record<string, unknown>;

function flag(value: unknown) {
  return value ? "yes" : "no";
}

export default async function PortfolioPage() {
  let payload: Record<string, unknown> | null = null;
  try {
    payload = await adminApiGet<Record<string, unknown>>("/internal/v1/portfolio");
  } catch {
    payload = null;
  }
  const canonical = (payload?.canonical_products as CommercialRow[]) || [];
  const commercial = (payload?.commercial_products as CommercialRow[]) || [];
  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Admin · Product portfolio</p>
      <h1 className="mt-3 font-serif text-4xl">Product portfolio</h1>
      <p className="mt-3 max-w-3xl text-muted">
        Nine internal canonical contracts manufacture the commercial catalogue. C01–C09 stay internal.
        Ontario Electricity Demand is the released base product; the 30 IESO analytical products are
        commercially visible with pipeline status shown below.
      </p>
      <p className="mt-4 text-sm text-muted">
        Commercial products: {String(payload?.commercial_visible_count ?? commercial.length)} · data available:{" "}
        {String(payload?.data_available_count ?? "—")} · API available: {String(payload?.api_available_count ?? "—")} ·
        downloads: {String(payload?.download_available_count ?? "—")}
      </p>
      <p className="mt-2 text-sm text-muted">
        Consumer products registered: {String(payload?.consumer_product_count ?? "—")} · commercially visible:{" "}
        {String(payload?.published_or_beta_exposed ?? "—")}
      </p>

      <section className="mt-10">
        <div className="flex items-end justify-between gap-4">
          <h2 className="font-serif text-2xl">Commercial products</h2>
          <Link href="/admin/consumer-products" className="text-sm text-teal hover:underline">
            Consumer backlog →
          </Link>
        </div>
        <div className="mt-4 overflow-x-auto rounded-lg border border-line bg-white">
          <table className="min-w-full text-left text-sm">
            <thead className="border-b border-line text-muted">
              <tr>
                {[
                  "Product",
                  "Family",
                  "Lifecycle",
                  "Delivery",
                  "Visible",
                  "Data",
                  "API",
                  "Download",
                  "P",
                  "E",
                  "D",
                  "M",
                  "Readiness",
                  "Canonical deps",
                  "Source deps",
                  "Missing sources",
                  "Blocked",
                  "Priority",
                ].map((h) => (
                  <th key={h} className="px-3 py-2 font-medium">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {commercial.map((row) => (
                <tr key={String(row.slug)} className="border-b border-line/70 align-top">
                  <td className="px-3 py-2">{String(row.name)}</td>
                  <td className="px-3 py-2">{String(row.product_family || "—")}</td>
                  <td className="px-3 py-2">{String(row.lifecycle || "—")}</td>
                  <td className="px-3 py-2">{String(row.delivery_status || "—")}</td>
                  <td className="px-3 py-2">{flag(row.commercial_visible)}</td>
                  <td className="px-3 py-2">{flag(row.data_available)}</td>
                  <td className="px-3 py-2">{flag(row.api_available)}</td>
                  <td className="px-3 py-2">{flag(row.download_available)}</td>
                  <td className="px-3 py-2">{String(row.published_count ?? "—")}</td>
                  <td className="px-3 py-2">{String(row.equation_count ?? "—")}</td>
                  <td className="px-3 py-2">{String(row.derived_count ?? "—")}</td>
                  <td className="px-3 py-2">{String(row.modelled_count ?? "0")}</td>
                  <td className="px-3 py-2">{String(row.commercial_readiness || "—")}</td>
                  <td className="px-3 py-2">{String(row.canonical_dependencies || "—")}</td>
                  <td className="px-3 py-2">{String(row.source_dependencies || "—")}</td>
                  <td className="px-3 py-2">{String(row.missing_source_dependencies || "—")}</td>
                  <td className="px-3 py-2">{String(row.blocked_reason || "—")}</td>
                  <td className="px-3 py-2">{String(row.commercial_priority ?? "—")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <h2 className="mt-12 font-serif text-2xl">Internal canonical contracts</h2>
      <div className="mt-4 grid gap-4">
        {canonical.map((row) => (
          <Link
            key={String(row.slug)}
            href={`/admin/canonical-products/${row.slug}`}
            className="rounded-lg border border-line bg-white p-6 hover:border-teal"
          >
            <div className="flex justify-between gap-3">
              <h3 className="font-serif text-2xl">{String(row.code)} · {String(row.name)}</h3>
              <span className="text-xs uppercase text-muted">{String(row.status)}</span>
            </div>
            <p className="mt-3 text-sm text-muted">{String(row.purpose)}</p>
            <p className="mt-2 text-xs uppercase tracking-wide text-muted">
              grain {String(row.grain)} · {String(row.field_count)} fields · commercial {flag(row.commercial_exposed)}
            </p>
          </Link>
        ))}
      </div>
    </div>
  );
}
