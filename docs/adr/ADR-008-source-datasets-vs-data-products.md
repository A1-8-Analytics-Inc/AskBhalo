# ADR-008 — Separate source datasets from data products

## Status

Accepted

## Context

Consumers and internal tools easily treat “the IESO demand file” as “the Ask Bhalo demand product.” Those are different objects.

## Decision

Four distinct records exist in metadata and UX:

1. **Source dataset** — what IESO publishes
2. **Curated dataset / asset** — Ask Bhalo’s standardized table at one grain
3. **Metric** — a governed measure
4. **Data product** — a consumer bundle of assets, metrics, quality, lineage, and interfaces

## Consequences

A source can exist with no pipeline. A product can contain several curated assets. Navigation splits Sources from Data Products.
