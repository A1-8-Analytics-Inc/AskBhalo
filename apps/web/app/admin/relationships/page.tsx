"use client";

import { useEffect, useState } from "react";
import { RelationshipGraph } from "@/components/relationship-graph";

export default function RelationshipsPage() {
  const [entityId, setEntityId] = useState("ontario_demand");
  const [entityType, setEntityType] = useState("GlossaryTerm");
  const [graph, setGraph] = useState<{ nodes: Array<{ type: string; id: string; label: string }>; edges: Array<{ from_id: string; to_id: string; relationship: string }> } | null>(null);

  useEffect(() => {
    const url = `/admin-api/graph/neighborhood?entity_type=${encodeURIComponent(entityType)}&entity_id=${encodeURIComponent(entityId)}&depth=2`;
    fetch(url)
      .then((response) => (response.ok ? response.json() : null))
      .then(setGraph)
      .catch(() => setGraph(null));
  }, [entityId, entityType]);

  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Governance · Relationships</p>
      <h1 className="mt-3 font-serif text-4xl">Relationship explorer</h1>
      <p className="mt-3 max-w-3xl text-muted">
        PostgreSQL stores graph-ready edges. This explorer is generated from metadata. Try Ontario Demand, the
        demand product, or a metric slug.
      </p>
      <div className="mt-6 flex flex-wrap gap-3">
        <select
          value={entityType}
          onChange={(event) => setEntityType(event.target.value)}
          className="rounded-md border border-line px-3 py-2 text-sm"
        >
          {["GlossaryTerm", "Metric", "DataProduct", "SourceDataset", "CanonicalDataElement"].map((item) => (
            <option key={item}>{item}</option>
          ))}
        </select>
        <input
          value={entityId}
          onChange={(event) => setEntityId(event.target.value)}
          className="min-w-[240px] rounded-md border border-line px-3 py-2 text-sm"
        />
      </div>
      <div className="mt-8">
        <RelationshipGraph focusId={entityId} nodes={graph?.nodes || []} edges={graph?.edges || []} />
      </div>
    </div>
  );
}
