import Link from "next/link";
import { adminApiGet } from "@/lib/api";

export default async function CanonicalProductsPage() {
  let rows: Array<Record<string, unknown>> = [];
  try {
    const payload = await adminApiGet<{ data: Array<Record<string, unknown>> }>("/internal/v1/portfolio/canonical-products");
    rows = payload.data;
  } catch {
    rows = [];
  }
  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Admin · Canonical data contracts</p>
      <h1 className="mt-3 font-serif text-4xl">Canonical products</h1>
      <p className="mt-3 max-w-3xl text-muted">Logical contracts, not commercial source APIs. Incompatible grains stay on child assets.</p>
      <div className="mt-8 grid gap-4">
        {rows.map((row) => (
          <Link key={String(row.slug)} href={`/admin/canonical-products/${row.slug}`} className="rounded-lg border border-line bg-white p-6 hover:border-teal">
            <h2 className="font-serif text-2xl">{String(row.code)} {String(row.name)}</h2>
            <p className="mt-2 text-sm text-muted">{String(row.grain)}</p>
          </Link>
        ))}
      </div>
    </div>
  );
}
