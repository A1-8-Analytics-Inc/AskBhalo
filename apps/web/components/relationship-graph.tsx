"use client";

type Node = { type: string; id: string; label: string };
type Edge = { from_id: string; to_id: string; relationship: string; from_type?: string; to_type?: string };

export function RelationshipGraph({
  nodes,
  edges,
  focusId,
}: {
  nodes: Node[];
  edges: Edge[];
  focusId?: string;
}) {
  const uniqueNodes = nodes.slice(0, 24);
  const width = 920;
  const height = Math.max(420, 80 + uniqueNodes.length * 18);
  const cx = width / 2;
  const cy = height / 2;
  const radius = Math.min(cx, cy) - 90;
  const positions = uniqueNodes.map((node, index) => {
    const angle = (2 * Math.PI * index) / Math.max(uniqueNodes.length, 1) - Math.PI / 2;
    return {
      ...node,
      x: cx + radius * Math.cos(angle),
      y: cy + radius * Math.sin(angle),
    };
  });
  const byId = Object.fromEntries(positions.map((node) => [node.id, node]));

  if (!uniqueNodes.length) {
    return <p className="text-sm text-muted">No relationships recorded for this focus yet.</p>;
  }

  return (
    <div className="overflow-x-auto rounded-lg border border-line bg-white p-4">
      <svg viewBox={`0 0 ${width} ${height}`} className="min-w-[720px]" role="img" aria-label="Relationship graph">
        {edges.map((edge, index) => {
          const from = byId[edge.from_id];
          const to = byId[edge.to_id];
          if (!from || !to) return null;
          return (
            <g key={`${edge.from_id}-${edge.relationship}-${edge.to_id}-${index}`}>
              <line x1={from.x} y1={from.y} x2={to.x} y2={to.y} stroke="#C9C1B3" strokeWidth="1.2" />
            </g>
          );
        })}
        {positions.map((node) => (
          <g key={`${node.type}-${node.id}`}>
            <circle
              cx={node.x}
              cy={node.y}
              r={node.id === focusId ? 10 : 7}
              fill={node.id === focusId ? "#1F4E46" : "#8A9A74"}
            />
            <text x={node.x + 12} y={node.y + 4} fontSize="11" fill="#1B2430">
              {node.label}
            </text>
          </g>
        ))}
      </svg>
      <ul className="mt-4 space-y-2 text-sm">
        {edges.slice(0, 40).map((edge, index) => (
          <li key={`${edge.from_id}-${edge.to_id}-${index}`} className="text-muted">
            <span className="text-ink">{edge.from_id}</span>
            <span className="mx-2 text-xs uppercase tracking-wide">{edge.relationship.replaceAll("_", " ")}</span>
            <span className="text-ink">{edge.to_id}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
