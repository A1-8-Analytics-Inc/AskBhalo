# ADR-015 — Temporal completeness semantics

## Status

Accepted

## Context

Increment 01 quality rule DQ-DEMAND-007 treated `min(date)→max(date) inclusive × 24` as the expected hourly count. An open current market day was therefore labelled missing. A closed historical year with a genuine publisher gap was not distinguished from an unfinished reporting interval.

## Decision

Completeness is evaluated against the product grain and a publication-expectation record, not against `today × 24`.

States:

* **COMPLETE** — all observations expected for the evaluated closed period are present.
* **EXPECTED_PARTIAL** — the reporting interval is still open, or the source has not yet reasonably published remaining hours. This does not degrade product health.
* **SOURCE_LAG** — the publisher is behind its normal publishing window for a closed period.
* **PROCESSING_LAG** — Ask Bhalo has not processed an available source update within the configured freshness window. (Legacy alias: `LATE`.)
* **MISSING** — a closed period lacks observations required by the data contract.
* **UNKNOWN** — completeness cannot be determined.

For hour-ending 1–24 series, the current artifact's latest `(market_date, hour_ending)` is the source frontier. Hours after that frontier are EXPECTED_PARTIAL. Hours before the frontier that are absent are MISSING.

Publication expectation fields (`reporting_frequency`, `expected_publication_delay`, `expected_complete_after`, `market_timezone`, `reporting_calendar`, `partial_period_policy`, `historical_completeness_policy`) live on SourceDataset / CuratedAsset / DataProduct. The generic engine does not hard-code IESO behaviour.

## Consequences

Current-year YTD files can be incomplete for today without a quality failure. Historical publisher gaps such as 2025-05-01 HE01 remain MISSING and are stored as metadata. Values are never imputed.
