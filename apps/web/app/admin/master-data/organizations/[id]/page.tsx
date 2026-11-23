import { adminApiGet } from "@/lib/api";

export default async function OrganizationDetailPage({ params }: { params: { id: string } }) {
  let org: Record<string, unknown> | null = null;
  try {
    org = await adminApiGet<Record<string, unknown>>(
      `/internal/v1/master-data/organizations/${encodeURIComponent(params.id)}`,
    );
  } catch {
    org = null;
  }
  if (!org) {
    return (
      <div className="mx-auto max-w-6xl px-6 py-16">
        <h1 className="font-serif text-3xl">Organization unavailable</h1>
      </div>
    );
  }
  const aliases = (org.aliases as Array<Record<string, string>>) || [];
  const rels = (org.relationships as Array<Record<string, string>>) || [];
  const graph = (org.graph as Array<Record<string, string>>) || [];
  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Electricity distributor</p>
      <h1 className="mt-3 font-serif text-4xl">{String(org.display_name)}</h1>
      <p className="mt-2 font-mono text-xs text-muted">{String(org.canonical_id)}</p>
      <div className="mt-10 grid gap-6 md:grid-cols-3">
        <section className="rounded-lg border border-line bg-white p-6">
          <h2 className="font-serif text-2xl">Aliases</h2>
          <ul className="mt-3 space-y-2 text-sm">
            {aliases.map((row) => (
              <li key={`${row.alias}-${row.alias_type}`}>
                {row.alias} <span className="text-muted">({row.alias_type})</span>
              </li>
            ))}
          </ul>
        </section>
        <section className="rounded-lg border border-line bg-white p-6">
          <h2 className="font-serif text-2xl">Metrics</h2>
          <ul className="mt-3 space-y-2 text-sm text-muted">
            {graph.filter((row) => row.relationship_type === "HAS_METRIC").map((row) => (
              <li key={row.target_entity_id}>{row.target_entity_id}</li>
            ))}
          </ul>
        </section>
        <section className="rounded-lg border border-line bg-white p-6">
          <h2 className="font-serif text-2xl">Territory</h2>
          <ul className="mt-3 space-y-2 text-sm text-muted">
            {((org.service_territories as Array<Record<string, string>>) || []).map((row) => (
              <li key={row.name}>{row.name}</li>
            ))}
          </ul>
        </section>
      </div>
      <section className="mt-8 rounded-lg border border-line bg-white p-6">
        <h2 className="font-serif text-2xl">Predecessor / successor</h2>
        <ul className="mt-3 space-y-2 text-sm">
          {rels.map((row) => (
            <li key={`${row.relationship_type}-${row.from_id}-${row.to_id}`}>
              {row.relationship_type} · {row.effective_from || "undated"}
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
