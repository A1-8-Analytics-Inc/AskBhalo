# ADR-017 — Record-count reconciliation

## Status

Accepted

## Context

Stewards could not answer why curated counts differed from source file counts.

## Decision

Every ingestion stores:

```text
source_records_discovered
source_records_downloaded
source_records_parsed
source_records_parse_failed
source_records_standardized
source_records_standardization_failed
source_records_quality_rejected
source_records_duplicate
source_records_published
source_records_updated
source_records_unchanged
```

Where applicable:

* discovered ≈ parsed + parse_failed
* parsed ≈ standardized unique grains + standardization_failed + duplicate extras
* standardized ≈ published + updated + unchanged + quality_rejected (for that run)

API: `GET /api/v1/data-products/{slug}/reconciliation`.

## Consequences

Lost records are explainable. Failed rows are not silently dropped; non-published fates are retained.
