# ADR-016 — Source vs processing quality attribution

## Status

Accepted

## Context

Consumers need to know whether a quality issue was inherited from the authoritative publisher or introduced by Ask Bhalo processing.

## Decision

Ingestion, completeness, and health records carry `quality_origin`:

* **SOURCE** — the publisher supplied incomplete, malformed, or duplicate data, or is lagging.
* **BHALO** — Ask Bhalo failed to parse, standardize, load, or refresh valid source data in time (PROCESSING_LAG).
* **MIXED** — both classes of issue are present.
* **UNKNOWN** — origin cannot be determined.

Malformed source values that fail critical quality rules (negative demand, duplicate grain, missing required fields) are SOURCE. Unexpected schema from the publisher is SOURCE. Seed/referential failures and pipeline exceptions default to BHALO.

Rejected records are written to `dq_record_fates`. Missing closed-period hours are written to `dq_missing_observations` without fabricating MW values.

## Consequences

Governance UI and API can separate source issues from Ask Bhalo processing issues. Product health remains usable when the only defect is a documented source gap.
