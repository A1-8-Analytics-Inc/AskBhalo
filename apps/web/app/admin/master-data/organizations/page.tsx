import Link from "next/link";
import { adminApiGet } from "@/lib/api";

export default async function OrganizationsPage() {
  let rows: Array<Record<string, unknown>> = [];
  try {
    const payload = await adminApiGet<{ data: Array<Record<string, unknown>> }>(
      "/internal/v1/master-data/organizations?organization_type=electricity_distributor",
    );
    rows = payload.data;
  } catch {
    rows = [];
  }
  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Admin · Master Data</p>
      <h1 className="mt-3 font-serif text-4xl">Organizations</h1>
      <p className="mt-3 max-w-3xl text-muted">
        Ontario Utility Master. Canonical IDs are Ask Bhalo identifiers. Historical names stay reconstructable.
      </p>
      <div className="mt-8 overflow-x-auto rounded-lg border border-line bg-white">
        <table className="min-w-full text-left text-sm">
          <thead className="border-b border-line text-muted">
            <tr>
              {["Canonical utility", "Type", "Status", "Aliases", "Historical names", "Territory", "Match", "Unresolved"].map((h) => (
                <th key={h} className="px-4 py-3 font-medium">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={String(row.canonical_id)} className="border-b border-line/70">
                <td className="px-4 py-2">
                  <Link href={`/admin/master-data/organizations/${row.canonical_id}`} className="text-teal hover:underline">
                    {String(row.display_name)}
                  </Link>
                </td>
                <td className="px-4 py-2">{String(row.organization_type)}</td>
                <td className="px-4 py-2">{String(row.current_status)}</td>
                <td className="px-4 py-2">{String(row.alias_count)}</td>
                <td className="px-4 py-2">{Array.isArray(row.historical_names) ? (row.historical_names as string[]).slice(0, 2).join(", ") : "—"}</td>
                <td className="px-4 py-2">{Array.isArray(row.service_territories) && row.service_territories.length ? "yes" : "—"}</td>
                <td className="px-4 py-2">{String(row.match_confidence)}</td>
                <td className="px-4 py-2">{String(row.unresolved_issues)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
