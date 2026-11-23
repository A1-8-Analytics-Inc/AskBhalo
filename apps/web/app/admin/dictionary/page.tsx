import { adminApiGet } from "@/lib/api";

export default async function DictionaryPage() {
  let payload: Record<string, unknown> | null = null;
  try {
    payload = await adminApiGet<Record<string, unknown>>("/internal/v1/governance/dictionary");
  } catch {
    payload = null;
  }
  const fields = (payload?.fields as Array<Record<string, unknown>>) || [];
  const elements = (payload?.canonical_elements as Array<Record<string, unknown>>) || [];
  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Governance · Dictionary</p>
      <h1 className="mt-3 font-serif text-4xl">Data dictionary</h1>
      <p className="mt-3 max-w-3xl text-muted">
        Physical source fields map many-to-one onto canonical data elements. Mappings are explicit and versioned.
      </p>
      <h2 className="mt-10 font-serif text-2xl">Canonical data elements</h2>
      <div className="mt-4 overflow-x-auto rounded-lg border border-line bg-white">
        <table className="min-w-full text-left text-sm">
          <thead className="border-b border-line text-muted">
            <tr>
              {["Slug", "Name", "Type", "Unit"].map((h) => (
                <th key={h} className="px-4 py-3 font-medium">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {elements.map((row) => (
              <tr key={String(row.slug)} className="border-b border-line/70">
                <td className="px-4 py-2">{String(row.slug)}</td>
                <td className="px-4 py-2">{String(row.display_name)}</td>
                <td className="px-4 py-2">{String(row.canonical_data_type)}</td>
                <td className="px-4 py-2">{String(row.unit || "—")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <h2 className="mt-10 font-serif text-2xl">Source fields</h2>
      <div className="mt-4 overflow-x-auto rounded-lg border border-line bg-white">
        <table className="min-w-full text-left text-sm">
          <thead className="border-b border-line text-muted">
            <tr>
              {["Source field", "Canonical field", "Types", "Unit", "Grain"].map((h) => (
                <th key={h} className="px-4 py-3 font-medium">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {fields.map((row) => (
              <tr key={String(row.id)} className="border-b border-line/70">
                <td className="px-4 py-2">{String(row.source_field_name)}</td>
                <td className="px-4 py-2">{String(row.canonical_field_name)}</td>
                <td className="px-4 py-2">
                  {String(row.physical_data_type)} → {String(row.canonical_data_type)}
                </td>
                <td className="px-4 py-2">{String(row.unit || "—")}</td>
                <td className="px-4 py-2">{String(row.grain)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
