import Link from "next/link";
import { adminApiGet, type ProductSummary } from "@/lib/api";

export default async function ProductRegistryPage() {
  let products: ProductSummary[] = [];
  try {
    const payload = await adminApiGet<{ data: ProductSummary[] }>("/internal/v1/data-products");
    products = payload.data;
  } catch {
    products = [];
  }
  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Admin · Products</p>
      <h1 className="mt-3 font-serif text-4xl">Product registry</h1>
      <p className="mt-3 max-w-3xl text-muted">
        Internal product configuration, coverage, and operational status. Customer catalog is a separate surface.
      </p>
      <div className="mt-10 grid gap-4">
        {products.map((product) => (
          <Link
            key={product.slug}
            href={`/admin/products/${product.slug}`}
            className="rounded-lg border border-line bg-white p-6 hover:border-teal"
          >
            <div className="flex flex-wrap justify-between gap-3">
              <h2 className="font-serif text-2xl">{product.name}</h2>
              <span className="text-xs uppercase tracking-wide text-muted">
                {product.product_health || product.quality_status || "unknown"}
              </span>
            </div>
            <p className="mt-3 text-sm text-muted">{product.description}</p>
            <p className="mt-4 text-xs uppercase tracking-wide text-muted">
              {product.slug} · {product.version} · {product.product_status}
            </p>
          </Link>
        ))}
      </div>
    </div>
  );
}
