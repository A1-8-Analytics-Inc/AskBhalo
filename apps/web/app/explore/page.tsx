import { apiGet } from "@/lib/api";

export default async function ExplorePage() {
  let rows: Array<Record<string, unknown>> = [];
  try {
    const payload = await apiGet<{ data: Array<Record<string, unknown>> }>(
      "/api/v1/products/energy.ontario.electricity_demand/data?granularity=hourly&limit=48"
    );
    rows = payload.data;
  } catch {
    rows = [];
  }

  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Explore</p>
      <h1 className="mt-3 font-serif text-4xl">Ontario electricity demand</h1>
      <p className="mt-3 max-w-2xl text-muted">
        A thin preview of the published product. Use the API or downloads for analysis.
      </p>
      <div className="mt-8 overflow-x-auto rounded-lg border border-line bg-white">
        <table className="min-w-full text-left text-sm">
          <thead className="border-b border-line text-muted">
            <tr>
              {["Timestamp", "Ontario MW", "Market MW", "Quality"].map((h) => (
                <th key={h} className="px-4 py-3 font-medium">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 ? (
              <tr>
                <td className="px-4 py-6 text-muted" colSpan={4}>
                  No curated rows yet.
                </td>
              </tr>
            ) : (
              rows.map((row, index) => (
                <tr key={String(row.timestamp || index)} className="border-b border-line/70">
                  <td className="px-4 py-2">{String(row.timestamp || "—").slice(0, 19).replace("T", " ")}</td>
                  <td className="px-4 py-2">{Number(row.ontario_demand_mw).toLocaleString()}</td>
                  <td className="px-4 py-2">{Number(row.market_demand_mw).toLocaleString()}</td>
                  <td className="px-4 py-2 capitalize">{String(row.quality_status || "—")}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
