import { ProductDetail } from "@/components/product-detail";
import { adminApiGet, apiUrl, type Envelope, type ProductSummary } from "@/lib/api";

export default async function ProductPage({ params }: { params: { slug: string } }) {
  const slug = params.slug;
  let product: ProductSummary | null = null;
  let hourly: Envelope<Record<string, unknown>> | null = null;
  let daily: Envelope<Record<string, unknown>> | null = null;
  let annual: Envelope<Record<string, unknown>> | null = null;
  let health: Record<string, unknown> | null = null;
  let quality: Record<string, unknown> | null = null;
  let lineage: Record<string, unknown> | null = null;
  let metrics: { data: Record<string, string>[] } | null = null;
  let schema: Record<string, unknown> | null = null;
  let assets: Array<Record<string, string>> = [];
  let sources: Array<Record<string, string>> = [];
  let dictionary: Array<Record<string, string>> = [];
  let forecasts: Array<Record<string, unknown>> = [];
  let performance: Record<string, unknown> | null = null;

  try {
      product = await adminApiGet<ProductSummary>(`/internal/v1/data-products/${slug}`);
    const [h, d, a, q, l, m, s, assetsPayload, sourcesPayload, dictionaryPayload, healthPayload, forecastPayload, performancePayload] = await Promise.all([
      adminApiGet<Envelope<Record<string, unknown>>>(`/internal/v1/data-products/${slug}/data?granularity=hourly&limit=168`),
      adminApiGet<Envelope<Record<string, unknown>>>(`/internal/v1/data-products/${slug}/data?granularity=daily&limit=60`),
      adminApiGet<Envelope<Record<string, unknown>>>(`/internal/v1/data-products/${slug}/data?granularity=annual`),
      adminApiGet<Record<string, unknown>>(`/internal/v1/data-products/${slug}/quality`),
      adminApiGet<Record<string, unknown>>(`/internal/v1/data-products/${slug}/lineage`),
      adminApiGet<{ data: Record<string, string>[] }>(`/internal/v1/data-products/${slug}/metrics`),
      adminApiGet<Record<string, unknown>>(`/internal/v1/data-products/${slug}/schema`),
      adminApiGet<{ data: Array<Record<string, string>> }>(`/internal/v1/data-products/${slug}/assets`),
      adminApiGet<{ data: Array<Record<string, string>> }>(`/internal/v1/data-products/${slug}/sources`),
      adminApiGet<{ data: Array<Record<string, string>> }>(`/internal/v1/data-products/${slug}/dictionary`),
      adminApiGet<Record<string, unknown>>(`/internal/v1/data-products/${slug}/health`),
      adminApiGet<{ data: Array<Record<string, unknown>> }>(
        `/internal/v1/data-products/${slug}/data?view=forecast&limit=48`
      ).catch(() => ({ data: [] })),
      adminApiGet<Record<string, unknown>>(
        `/internal/v1/data-products/${slug}/analytics/forecast-performance`
      ).catch(() => null),
    ]);
    hourly = h;
    daily = d;
    annual = a;
    quality = q;
    lineage = l;
    health = healthPayload;
    metrics = m;
    schema = s;
    assets = assetsPayload.data;
    sources = sourcesPayload.data;
    dictionary = dictionaryPayload.data;
    forecasts = (forecastPayload as { data?: Array<Record<string, unknown>> })?.data || [];
    performance = performancePayload as Record<string, unknown> | null;
  } catch {
    product = product;
  }

  if (!product) {
    return (
      <div className="mx-auto max-w-6xl px-6 py-16">
        <h1 className="font-serif text-3xl">Product unavailable</h1>
        <p className="mt-3 text-muted">Start the API and ingest IESO demand data to view this product.</p>
      </div>
    );
  }

  return (
    <ProductDetail
      product={product}
      hourly={hourly}
      daily={daily}
      annual={annual}
      quality={quality}
      lineage={lineage}
      health={health}
      metrics={metrics?.data || []}
      schema={schema}
      assets={assets}
      sources={sources}
      dictionary={dictionary}
      forecasts={forecasts}
      performance={performance}
      csvUrl={apiUrl(`/api/v1/products/${slug}/download?format=csv`)}
      parquetUrl={apiUrl(`/api/v1/products/${slug}/download?format=parquet`)}
    />
  );
}
