import { adminApiGet } from "@/lib/api";

export default async function TerritoriesPage() {
  let rows: Array<Record<string, unknown>> = [];
  try {
    const payload = await adminApiGet<{ data: Array<Record<string, unknown>> }>(
      "/internal/v1/master-data/service-territories",
    );
    rows = payload.data;
  } catch {
    rows = [];
  }
  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Admin · Master Data</p>
      <h1 className="mt-3 font-serif text-4xl">Service territories</h1>
      <p className="mt-3 max-w-3xl text-muted">
        Current GIS archives are catalogued. Historical polygons and census overlays remain future work.
      </p>
      <div className="mt-8 grid gap-4">
        {rows.map((row) => (
          <article key={String(row.id)} className="rounded-lg border border-line bg-white p-6">
            <h2 className="font-serif text-2xl">{String(row.name)}</h2>
            <p className="mt-2 text-sm text-muted">{String(row.notes || "")}</p>
            <p className="mt-3 text-xs uppercase tracking-wide text-muted">
              {String(row.energy_type)} · geometry {row.geometry_available ? "available" : "not ingested"} · version{" "}
              {String(row.geometry_version || "unknown")}
            </p>
          </article>
        ))}
      </div>
    </div>
  );
}
