import { AdminErrorBanner } from "@/components/admin-error-banner";
import { adminApiGet } from "@/lib/api";

export default async function DistributorCoveragePage() {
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
      <h1 className="mt-3 font-serif text-4xl">Distributor Data Coverage</h1>
      <p className="mt-3 max-w-3xl text-muted">Organization resolution, years loaded, and native RRR grains. Unresolved names stay in the Resolution Queue.</p>
      <AdminErrorBanner error={error} />
      <dl className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-3 text-sm">
        {[
          ["Profile rows", snapshot.profile_rows],
          ["Customer/connection rows", snapshot.customer_rows],
          ["Demand/consumption rows", snapshot.demand_rows],
          ["Reliability rows", snapshot.reliability_rows],
          ["Service quality rows", snapshot.service_quality_rows],
          ["Matched", snapshot.matched_resolutions],
          ["Unmatched", snapshot.unmatched_resolutions],
          ["Ambiguous", snapshot.ambiguous_resolutions],
          ["Rejected", snapshot.rejected_resolutions],
          ["Match %", snapshot.organization_match_pct],
          ["Years", Array.isArray(snapshot.reporting_years) ? (snapshot.reporting_years as number[]).join(", ") : "—"],
          ["Generic rate classes", snapshot.rate_classes],
        ].map(([k, v]) => (
          <div key={String(k)}>
            <dt className="text-muted">{k}</dt>
            <dd className="mt-1 font-serif text-2xl">{String(v ?? "—")}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}
