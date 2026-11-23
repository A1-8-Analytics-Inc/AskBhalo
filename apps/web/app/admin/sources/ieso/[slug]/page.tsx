import { SourceDatasetDetail } from "@/components/source-dataset-detail";
import { adminApiGet } from "@/lib/api";

export default async function IesoDatasetPage({ params }: { params: { slug: string } }) {
  let dataset: Record<string, unknown> | null = null;
  try {
    dataset = await adminApiGet<Record<string, unknown>>(`/internal/v1/sources/ieso/datasets/${params.slug}`);
  } catch {
    dataset = null;
  }
  if (!dataset) {
    return (
      <div className="mx-auto max-w-6xl px-6 py-16">
        <h1 className="font-serif text-3xl">Dataset unavailable</h1>
        <p className="mt-3 text-muted">Run the IESO catalog scan and confirm the API is running.</p>
      </div>
    );
  }
  return <SourceDatasetDetail dataset={dataset as never} />;
}
