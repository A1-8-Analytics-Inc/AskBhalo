import { AdminErrorBanner } from "@/components/admin-error-banner";
import { adminApiGet } from "@/lib/api";

export default async function DistributorMetricsPage() {
  let snapshot: Record<string, unknown> = {};
  let error: unknown = null;
  try {
    snapshot = await adminApiGet<Record<string, unknown>>("/internal/v1/admin/oeb-productization");
  } catch (exc) {
    error = exc;
  }
  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Admin · OEB Wave 1</p>
      <h1 className="mt-3 font-serif text-4xl">Distributor Metric Coverage</h1>
      <p className="mt-3 max-w-3xl text-muted">Verified source mappings for Wave 1 RRR fields. Element names were read from live Access XML.</p>
      <AdminErrorBanner error={error} />
      <dl className="mt-10 grid gap-4 sm:grid-cols-2 text-sm">
        <div><dt className="text-muted">Verified mappings</dt><dd className="mt-1 font-serif text-2xl">{String(snapshot.verified_mappings ?? "—")}</dd></div>
        <div><dt className="text-muted">Mapping count</dt><dd className="mt-1 font-serif text-2xl">{String(snapshot.mapping_count ?? "—")}</dd></div>
      </dl>
    </div>
  );
}
