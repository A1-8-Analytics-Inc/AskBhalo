# ADR-018 — Product and metric health propagation

## Status

Accepted

## Context

Increment 02 stored a composed product with source roles (PRIMARY, HISTORICAL, SUPPORTING, VALIDATION, OPTIONAL) but product health treated planned assets as PARTIAL and did not use roles.

## Decision

Health is layered: source, pipeline, dataset, metric, product.

Product statuses: `healthy`, `degraded`, `stale`, `failed`, `unknown`.

Health is not coverage and not maturity (ADR-020). Only ACTIVE dependencies required for the current release affect product health (ADR-021).

Impact uses Increment 02 relationship roles **and** dependency activation:

* An ACTIVE, required PRIMARY or productized HISTORICAL source is **critical**.
* A PLANNED PRIMARY source (Real-time Totals) does not affect current health.
* SUPPORTING / OPTIONAL / RELATED / catalogued-only HISTORICAL do not fail the live product.
* VALIDATION failures degrade at most.

EXPECTED_PARTIAL does not degrade product health. Planned assets never yield a `partial` health status.

Graph edges used for impact: `DATASET_HEALTH_AFFECTS_METRIC`, `METRIC_HEALTH_AFFECTS_PRODUCT`, `QUALITY_RESULT_AFFECTS_PRODUCT`, plus existing `DATASET_FEEDS_PRODUCT` / `DATASET_SUPPORTS_METRIC`.

## Consequences

A failed optional source does not fail Ontario Electricity Demand. A failed published hourly actuals asset does. Metrics Intelligence Matrix includes metric health, source health, freshness, and completeness.
