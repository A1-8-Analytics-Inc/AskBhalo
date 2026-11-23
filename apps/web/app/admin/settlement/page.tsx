import { adminApiGet } from "@/lib/api";

export default async function SettlementPage() {
  let equations: Array<Record<string, unknown>> = [];
  let crosswalk: Array<Record<string, unknown>> = [];
  try {
    equations = (await adminApiGet<{ data: Array<Record<string, unknown>> }>("/internal/v1/portfolio/settlement-equations")).data;
    crosswalk = (await adminApiGet<{ data: Array<Record<string, unknown>> }>("/internal/v1/portfolio/settlement-crosswalk")).data;
  } catch {
    equations = [];
  }
  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Admin · Settlement</p>
      <h1 className="mt-3 font-serif text-4xl">Settlement equation registry</h1>
      <p className="mt-3 max-w-3xl text-muted">Not a settlement calculator. Expired pre-MRP equations cannot map onto active 2026 products.</p>
      <div className="mt-8 overflow-x-auto rounded-lg border border-line bg-white">
        <table className="min-w-full text-left text-sm">
          <thead className="border-b border-line text-muted">
            <tr>{["Charge", "Status", "Market", "Reproducibility", "Nonpublic inputs"].map((h) => <th key={h} className="px-3 py-2 font-medium">{h}</th>)}</tr>
          </thead>
          <tbody>
            {equations.map((row) => (
              <tr key={String(row.equation_id)} className="border-b border-line/70">
                <td className="px-3 py-2">{String(row.charge_type)} {String(row.charge_type_name)}</td>
                <td className="px-3 py-2">{String(row.status)}</td>
                <td className="px-3 py-2">{String(row.market_version)}</td>
                <td className="px-3 py-2">{String(row.reproducibility_status)}</td>
                <td className="px-3 py-2">{String(row.required_nonpublic_inputs || "—")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <h2 className="mt-10 font-serif text-2xl">Metric settlement crosswalk</h2>
      <div className="mt-4 overflow-x-auto rounded-lg border border-line bg-white">
        <table className="min-w-full text-left text-sm">
          <thead className="border-b border-line text-muted">
            <tr>{["Metric", "Charge", "Relationship", "Claim allowed"].map((h) => <th key={h} className="px-3 py-2 font-medium">{h}</th>)}</tr>
          </thead>
          <tbody>
            {crosswalk.map((row) => (
              <tr key={`${row.metric}-${row.charge_type}`} className="border-b border-line/70">
                <td className="px-3 py-2">{String(row.metric)}</td>
                <td className="px-3 py-2">{String(row.charge_type)}</td>
                <td className="px-3 py-2">{String(row.relationship_type)}</td>
                <td className="px-3 py-2">{row.settlement_claim_allowed ? "yes" : "no"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
