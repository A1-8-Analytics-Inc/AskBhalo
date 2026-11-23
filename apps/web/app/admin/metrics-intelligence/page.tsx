import Link from "next/link";
import { adminApiGet } from "@/lib/api";

export default async function MetricsIntelligencePage() {
  let metrics: Array<Record<string, unknown>> = [];
  try {
    const payload = await adminApiGet<{ data: Array<Record<string, unknown>> }>("/internal/v1/metrics");
    metrics = payload.data;
  } catch {
    metrics = [];
  }
  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Admin · Metrics intelligence</p>
      <h1 className="mt-3 font-serif text-4xl">Metrics intelligence matrix</h1>
      <p className="mt-3 max-w-3xl text-muted">
        Certification, health, source dependency and product membership for every governed metric.
      </p>
      <div className="mt-8 overflow-x-auto rounded-lg border border-line bg-white">
        <table className="min-w-full text-left text-sm">
          <thead className="border-b border-line text-muted">
            <tr>
              {["Metric", "Publisher", "Certification", "Health", "Time grain", "Rate class", "Imputed zeros", "Benchmark", "Utility join"].map((h) => (
                <th key={h} className="px-4 py-3 font-medium">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {metrics.map((row) => (
              <tr key={String(row.metric_slug)} className="border-b border-line/70">
                <td className="px-4 py-2">
                  <Link href={`/admin/metrics/${row.metric_slug}`} className="text-teal hover:underline">
                    {String(row.metric)}
                  </Link>
                </td>
                <td className="px-4 py-2">{String(row.publisher_slug || row.source_publisher || "—")}</td>
                <td className="px-4 py-2">{String(row.certification_status)}</td>
                <td className="px-4 py-2">{String(row.metric_health || "—")}</td>
                <td className="px-4 py-2">{String(row.time_grain || "—")}</td>
                <td className="px-4 py-2">{String(row.rate_class_scope || "—")}</td>
                <td className="px-4 py-2">{row.publisher_imputed_zeros ? "yes" : "no"}</td>
                <td className="px-4 py-2">{row.suitable_for_utility_benchmarking ? "yes" : "no"}</td>
                <td className="px-4 py-2">{row.joinable_via_utility_master ? "yes" : "no"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
