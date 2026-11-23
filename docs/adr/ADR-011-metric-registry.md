# ADR-011 — Metric registry

## Status

Accepted

## Context

Charts and API columns were the de facto metric list. That cannot support certification, formula lineage, or commercial trust.

## Decision

Metrics are registered objects with certification states DRAFT, EXPERIMENTAL, VALIDATED, CERTIFIED, DEPRECATED. Only validated and certified metrics are marketed as trusted. Derived metrics require formula, grain, lineage, and version. Forecast-error metrics remain draft until source semantics are ingested and validated.

## Consequences

The metrics intelligence matrix is an API, not a spreadsheet. Draft metrics can exist for catalogued-but-not-ingested sources.
