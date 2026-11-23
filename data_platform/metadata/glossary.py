from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from data_platform.models.semantic import GlossaryTerm, TermRelation

# Explicit synonym table. Relation type is required; apparent synonyms are not assumed identical.
SYNONYM_TABLE: list[tuple[str, str, str]] = [
    ("Ontario Load", "Ontario Demand", "LEGACY_TERM"),
    ("Power Demand", "Electricity Demand", "CLOSE"),
    ("FSA", "Forward Sortation Area", "ABBREVIATION"),
    ("LMP", "Locational Marginal Price", "ABBREVIATION"),
    ("OZP", "Ontario Zonal Price", "ABBREVIATION"),
    ("OR", "Operating Reserve", "ABBREVIATION"),
]


def normalize_label(value: str) -> str:
    return " ".join(value.lower().split())


def resolve_label(label: str) -> dict[str, str] | None:
    """Resolve a label against the governed synonym table without a database."""
    needle = normalize_label(label)
    for source, preferred, relation in SYNONYM_TABLE:
        if needle == normalize_label(source) or needle == normalize_label(preferred):
            return {
                "query": label,
                "matched": source if needle == normalize_label(source) else preferred,
                "preferred_term": preferred,
                "relation_type": relation if needle == normalize_label(source) else "EXACT",
            }
    return None


def resolve_term(session: Session, query: str) -> dict | None:
    """Resolve a user-facing label to a glossary term and relation type."""
    table_hit = resolve_label(query)
    needle = query.strip()
    term = session.scalar(
        select(GlossaryTerm).where(
            or_(
                func.lower(GlossaryTerm.term) == needle.lower(),
                func.lower(GlossaryTerm.preferred_term) == needle.lower(),
                func.lower(GlossaryTerm.slug) == needle.lower().replace(" ", "_"),
            )
        )
    )
    if term is None and table_hit:
        term = session.scalar(
            select(GlossaryTerm).where(func.lower(GlossaryTerm.preferred_term) == table_hit["preferred_term"].lower())
        )
    if term is None:
        return None
    relations = session.scalars(
        select(TermRelation).where(
            or_(TermRelation.from_term_id == term.id, TermRelation.to_term_id == term.id)
        )
    ).all()
    preferred = term
    relation_type = "EXACT"
    if term.preferred_term and term.preferred_term.lower() != term.term.lower():
        preferred_row = session.scalar(
            select(GlossaryTerm).where(func.lower(GlossaryTerm.term) == term.preferred_term.lower())
        )
        if preferred_row is not None:
            preferred = preferred_row
            outgoing = session.scalar(
                select(TermRelation).where(
                    TermRelation.from_term_id == term.id,
                    TermRelation.to_term_id == preferred_row.id,
                )
            )
            if outgoing is not None:
                relation_type = outgoing.relation_type
    if table_hit and table_hit["relation_type"] != "EXACT":
        relation_type = table_hit["relation_type"]
    return {
        "query": query,
        "term": term.term,
        "term_slug": term.slug,
        "preferred_term": preferred.term,
        "preferred_slug": preferred.slug,
        "relation_type": relation_type,
        "definition": preferred.canonical_definition,
        "source_definition": preferred.source_definition,
        "related_count": len(relations),
    }
