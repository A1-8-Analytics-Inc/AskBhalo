import { adminApiGet } from "@/lib/api";

export default async function CanonicalProductDetailPage({ params }: { params: { slug: string } }) {
  let row: Record<string, unknown> | null = null;
  try {
    row = await adminApiGet<Record<string, unknown>>(`/internal/v1/portfolio/canonical-products/${params.slug}`);
  } catch {
    row = null;
  }
  const fields = (row?.fields as Array<Record<string, unknown>>) || [];
  const assets = (row?.physical_assets as Array<Record<string, unknown>>) || [];
  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Canonical contract · {String(row?.code || "")}</p>
      <h1 className="mt-3 font-serif text-4xl">{String(row?.name || params.slug)}</h1>
      <p className="mt-3 max-w-3xl text-muted">{String(row?.purpose || "")}</p>
      <dl className="mt-8 grid gap-3 text-sm sm:grid-cols-2">
        <div><dt className="text-muted">Grain</dt><dd>{String(row?.grain)}</dd></div>
        <div><dt className="text-muted">Native grains</dt><dd>{String(row?.native_grains)}</dd></div>
        <div className="sm:col-span-2"><dt className="text-muted">Business key</dt><dd>{String(row?.business_key_notes)}</dd></div>
        <div className="sm:col-span-2"><dt className="text-muted">Vintage</dt><dd>{String(row?.vintage_strategy)}</dd></div>
      </dl>
      <h2 className="mt-10 font-serif text-2xl">Physical assets</h2>
      <ul className="mt-4 space-y-2 text-sm">
        {assets.map((asset) => (
          <li key={String(asset.slug)} className="rounded border border-line bg-white p-4">
            <strong>{String(asset.name)}</strong> · {String(asset.native_grain)} · table {String(asset.physical_table || "planned")} · key {String(asset.business_key)}
          </li>
        ))}
      </ul>
      <h2 className="mt-10 font-serif text-2xl">Fields</h2>
      <div className="mt-4 overflow-x-auto rounded-lg border border-line bg-white">
        <table className="min-w-full text-left text-sm">
          <thead className="border-b border-line text-muted">
            <tr>
              {["Canonical field", "Role", "Origin", "Class", "Source field", "Verification", "Unit", "Grain"].map((h) => (
                <th key={h} className="px-3 py-2 font-medium">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {fields.map((field) => {
              const verification = (field.verification as Array<Record<string, unknown>>) || [];
              return (
                <tr key={String(field.canonical_field)} className="border-b border-line/70">
                  <td className="px-3 py-2 font-mono text-xs">{String(field.canonical_field)}</td>
                  <td className="px-3 py-2">{String(field.field_role)}</td>
                  <td className="px-3 py-2">{String(field.value_origin)}</td>
                  <td className="px-3 py-2">{String(field.metric_classification || "—")}</td>
                  <td className="px-3 py-2">{String(field.source_field || "UNKNOWN")}</td>
                  <td className="px-3 py-2">{verification.map((v) => String(v.verification_status)).join(", ") || "—"}</td>
                  <td className="px-3 py-2">{String(field.unit || "—")}</td>
                  <td className="px-3 py-2">{String(field.grain)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
