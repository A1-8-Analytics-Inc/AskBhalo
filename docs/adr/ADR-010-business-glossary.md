# ADR-010 — Business glossary as first-class metadata

## Status

Accepted

## Context

Copying IESO captions into UI tooltips is not governance. Analysts need source wording and Ask Bhalo’s normalized meaning, plus typed synonyms.

## Decision

`GlossaryTerm` and `TermRelation` live in PostgreSQL. Source definition and canonical definition are separate fields. Synonym types include EXACT, CLOSE, BROADER, NARROWER, RELATED, LEGACY_TERM, ABBREVIATION.

## Consequences

OR means Operating Reserve, not Ontario. Ontario Load is a legacy label for Ontario Demand, not a second metric. The glossary is queryable via API and Governance UI.
