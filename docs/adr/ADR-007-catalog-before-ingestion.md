# ADR-007 — Catalog before ingestion

## Status

Accepted

## Context

IESO publishes dozens of reports. Ingesting all of them would delay the semantic layer and conflate discovery with pipeline completeness.

## Decision

Every publicly listed Data Directory report is catalogued. Ingestion remains selective. Cataloguing a dataset does not create an adapter or curated table.

## Consequences

Ask Bhalo can detect new, renamed, archived, or removed IESO datasets before engineering a pipeline. Product coverage can be planned against a complete inventory.
