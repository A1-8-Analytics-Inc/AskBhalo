import Link from "next/link";
import { adminApiGet } from "@/lib/api";

export default async function ProductHealthPage() {
  let products: Array<Record<string, string>> = [];
  try {
    const payload = await adminApiGet<{ products: Array<Record<string, string>> }>("/internal/v1/quality");
    products = payload.products || [];
  } catch {
    products = [];
  }
  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Admin · Health</p>
      <h1 className="mt-3 font-serif text-4xl">Product health</h1>
      <p className="mt-3 max-w-3xl text-muted">Operational trust for published product contracts.</p>
      <div className="mt-8 grid gap-4 md:grid-cols-2">
        {products.map((row) => (
          <Link key={row.slug} href={`/admin/products/${row.slug}`} className="rounded-lg border border-line bg-white p-6 hover:border-teal">
            <h2 className="font-serif text-2xl">{row.name}</h2>
            <p className="mt-2 text-sm uppercase tracking-wide text-muted">{row.product_health}</p>
            <p className="mt-2 text-xs uppercase text-muted">{row.product_maturity || row.product_status}</p>
          </Link>
        ))}
      </div>
    </div>
  );
}
