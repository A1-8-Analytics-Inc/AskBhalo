# ADR-013 — Product-level lineage

## Status

Accepted

## Context

Ingestion lineage (file hash → pipeline run) is necessary but not enough. Consumers ask which products depend on a source, which sources produce a metric, and which assets sit inside a product.

## Decision

Lineage is bidirectional and layered: source quality, dataset contract, and product health. Semantic edges plus product–source–metric coverage rows answer those questions structurally, in both directions.

## Consequences

Product health is operational trust of the published contract; planned child assets do not make a product PARTIAL (ADR-020). Source pages show dependent products even when the source is catalog-only.
