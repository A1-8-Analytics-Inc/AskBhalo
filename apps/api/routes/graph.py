from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from apps.api.deps import get_db
from data_platform.models.semantic import SemanticEdge

router = APIRouter(prefix="/graph", tags=["Knowledge Graph"])


def _serialize(edge: SemanticEdge) -> dict:
    return {
        "relationship_id": str(edge.id),
        "source_entity_type": edge.source_entity_type,
        "source_entity_id": edge.source_entity_id,
        "relationship_type": edge.relationship_type,
        "target_entity_type": edge.target_entity_type,
        "target_entity_id": edge.target_entity_id,
        "confidence": edge.confidence,
        "relationship_status": edge.relationship_status,
        "valid_from": edge.valid_from,
        "valid_to": edge.valid_to,
        "provenance": edge.provenance,
    }


@router.get("")
def list_edges(
    relationship_type: str | None = None,
    entity_type: str | None = None,
    limit: int = Query(500, ge=1, le=2000),
    db: Session = Depends(get_db),
) -> dict:
    stmt = select(SemanticEdge).where(SemanticEdge.relationship_status == "active")
    if relationship_type:
        stmt = stmt.where(SemanticEdge.relationship_type == relationship_type)
    if entity_type:
        stmt = stmt.where(
            or_(
                SemanticEdge.source_entity_type == entity_type,
                SemanticEdge.target_entity_type == entity_type,
            )
        )
    rows = db.scalars(stmt.limit(limit)).all()
    return {"data": [_serialize(row) for row in rows], "count": len(rows)}


@router.get("/neighborhood", tags=["Knowledge Graph", "Lineage"])
def neighborhood(
    entity_type: str = Query(...),
    entity_id: str = Query(...),
    depth: int = Query(1, ge=1, le=3),
    db: Session = Depends(get_db),
) -> dict:
    frontier = {(entity_type, entity_id)}
    collected: list[SemanticEdge] = []
    seen_ids: set = set()
    for _ in range(depth):
        ids = {item[1] for item in frontier}
        rows = db.scalars(
            select(SemanticEdge).where(
                SemanticEdge.relationship_status == "active",
                or_(SemanticEdge.source_entity_id.in_(ids), SemanticEdge.target_entity_id.in_(ids)),
            )
        ).all()
        next_frontier = set()
        for edge in rows:
            if edge.id in seen_ids:
                continue
            seen_ids.add(edge.id)
            collected.append(edge)
            next_frontier.add((edge.source_entity_type, edge.source_entity_id))
            next_frontier.add((edge.target_entity_type, edge.target_entity_id))
        frontier = next_frontier - frontier
    nodes = {}
    for edge in collected:
        for entity_type_name, entity_key in (
            (edge.source_entity_type, edge.source_entity_id),
            (edge.target_entity_type, edge.target_entity_id),
        ):
            nodes[(entity_type_name, entity_key)] = {
                "type": entity_type_name,
                "id": entity_key,
                "label": entity_key.replace("_", " "),
            }
    if not nodes:
        nodes[(entity_type, entity_id)] = {
            "type": entity_type,
            "id": entity_id,
            "label": entity_id.replace("_", " "),
        }
    return {
        "focus": {"type": entity_type, "id": entity_id},
        "depth": depth,
        "nodes": list(nodes.values()),
        "edges": [
            {
                "from_id": edge.source_entity_id,
                "from_type": edge.source_entity_type,
                "to_id": edge.target_entity_id,
                "to_type": edge.target_entity_type,
                "relationship": edge.relationship_type,
            }
            for edge in collected
        ],
    }
