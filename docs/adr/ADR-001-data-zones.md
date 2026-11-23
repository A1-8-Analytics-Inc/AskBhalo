# ADR-001 — Data zones

## Status

Accepted

## Context

Ask Bhalo must preserve what a publisher emitted and separately guarantee what consumers receive. Blending those concerns produces untrustworthy products.

## Decision

Four logical zones:

1. **Source** — registry metadata about publishers and datasets
2. **Raw** — immutable source artifacts and ingestion audits
3. **Standardized** — source-shaped, typed records
4. **Curated** — consumer-facing data product

APIs and downloads read curated data only.

## Consequences

Storage and schemas are more numerous than a single “clean table.” Consumers are insulated from IESO header changes until the contract is deliberately revised.
