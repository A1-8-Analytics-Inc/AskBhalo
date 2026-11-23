import { RelationshipGraph } from "@/components/relationship-graph";
import { adminApiGet } from "@/lib/api";

export default async function LineagePage() {
  let graph: { nodes: Array<{ type: string; id: string; label: string }>; edges: Array<{ from_id: string; to_id: string; relationship: string }> } | null =
    null;
  try {
    graph = await adminApiGet(`/internal/v1/graph/neighborhood?entity_type=DataProduct&entity_id=energy.ontario.electricity_demand&depth=2`);
  } catch {
    graph = null;
  }
  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Governance · Lineage</p>
      <h1 className="mt-3 font-serif text-4xl">Product lineage</h1>
      <p className="mt-3 max-w-3xl text-muted">
        Ontario Electricity Demand is a composed product. Lineage is generated from stored relationships, not a
        hard-coded diagram.
      </p>
      <div className="mt-8">
        <RelationshipGraph
          focusId="energy.ontario.electricity_demand"
          nodes={graph?.nodes || []}
          edges={graph?.edges || []}
        />
      </div>
    </div>
  );
}
