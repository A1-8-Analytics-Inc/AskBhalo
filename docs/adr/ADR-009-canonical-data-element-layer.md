# ADR-009 — Canonical data element layer

## Status

Accepted

## Context

Publishers use many physical names for overlapping concepts (`Ontario Demand`, `ONTARIO_DEMAND`, `Demand`). Treating each name as a new business concept explodes the glossary.

## Decision

Physical fields (`DataElement`) map many-to-one onto `CanonicalDataElement` through versioned mappings. Glossary terms attach to canonical elements, not automatically to every source column name.

## Consequences

Mappings must be explicit. Ambiguous names are not auto-merged. Schema evolution is tracked on the physical field, not by silent rename.
