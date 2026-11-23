import { ResolutionQueue } from "@/components/resolution-queue";
import { adminApiGet } from "@/lib/api";

export default async function ResolutionPage() {
  let rows: Array<Record<string, unknown>> = [];
  try {
    const payload = await adminApiGet<{ data: Array<Record<string, unknown>> }>(
      "/internal/v1/master-data/resolution-queue",
    );
    rows = payload.data;
  } catch {
    rows = [];
  }
  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Admin · Master Data</p>
      <h1 className="mt-3 font-serif text-4xl">Entity resolution queue</h1>
      <p className="mt-3 max-w-3xl text-muted">
        Ambiguous and unmatched source utility names. Uncertain fuzzy matches are never auto-approved.
      </p>
      <div className="mt-8">
        <ResolutionQueue rows={rows} />
      </div>
    </div>
  );
}
