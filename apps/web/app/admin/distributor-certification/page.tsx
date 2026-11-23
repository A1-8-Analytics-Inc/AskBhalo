import Link from "next/link";
import { AdminErrorBanner } from "@/components/admin-error-banner";
import { adminApiGet } from "@/lib/api";

function flag(value: unknown) {
  return value ? "yes" : "no";
}

export default async function DistributorCertificationPage() {
  let snapshot: Record<string, unknown> = {};
  let error: unknown = null;
  try {
    snapshot = await adminApiGet<Record<string, unknown>>("/internal/v1/admin/oeb-productization");
  } catch (exc) {
    error = exc;
  }
  const products = (snapshot.products as Array<Record<string, unknown>>) || [];
  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Admin · OEB Wave 1</p>
      <h1 className="mt-3 font-serif text-4xl">Distributor Product Certification</h1>
      <p className="mt-3 max-w-3xl text-muted">Independent Beta promotion. Product 27 is not gated here.</p>
      <AdminErrorBanner error={error} />
      <div className="mt-10 overflow-x-auto rounded-lg border border-line bg-white">
        <table className="min-w-full text-left text-sm">
          <thead className="border-b border-line text-muted">
            <tr>
              {["#", "Product", "Lifecycle", "Readiness", "API", "Download", "Quality", "Sources"].map((h) => (
                <th key={h} className="px-3 py-2 font-medium">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {products.map((row) => (
              <tr key={String(row.slug)} className="border-b border-line/70">
                <td className="px-3 py-2">{String(row.product_code)}</td>
                <td className="px-3 py-2"><Link href={`/data-products/${row.slug}`} className="text-teal hover:underline">{String(row.name)}</Link></td>
                <td className="px-3 py-2">{String(row.lifecycle)}</td>
                <td className="px-3 py-2">{String(row.commercial_readiness)}</td>
                <td className="px-3 py-2">{flag(row.api_available)}</td>
                <td className="px-3 py-2">{flag(row.download_available)}</td>
                <td className="px-3 py-2">{String(row.quality)}</td>
                <td className="px-3 py-2">{String(row.source_dependencies || "—")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
