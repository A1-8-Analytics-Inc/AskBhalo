import { AdminErrorBanner } from "@/components/admin-error-banner";
import { apiGet } from "@/lib/api";
import ProductCatalogue, { CatalogueSummary, PublicProduct } from "./catalogue";

export default async function DataProductsPage() {
  let products: PublicProduct[] = [];
  let summary: CatalogueSummary | null = null;
  let error: unknown = null;
  try {
    const payload = await apiGet<{ data: PublicProduct[]; summary?: CatalogueSummary }>("/api/v1/products");
    products = payload.data;
    summary = payload.summary ?? null;
  } catch (exc) {
    error = exc;
    products = [];
  }

  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Catalog</p>
      <h1 className="mt-3 font-serif text-4xl">Data products</h1>
      <p className="mt-3 max-w-2xl text-muted">
        Commercially listed Ask Bhalo products. Catalogue presence does not mean every data API is live.
      </p>
      <AdminErrorBanner error={error} />
      {error ? null : products.length === 0 ? (
        <div className="mt-10 rounded-lg border border-line bg-white p-8 text-muted">
          No products are available yet.
        </div>
      ) : (
        <ProductCatalogue products={products} summary={summary} />
      )}
    </div>
  );
}
