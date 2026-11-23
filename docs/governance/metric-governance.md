# Metric governance

Metrics are governed objects (`sem_metrics`), not chart labels.

## Certification

| State | Meaning |
| --- | --- |
| DRAFT | Declared; source not ingested or semantics not validated |
| EXPERIMENTAL | Computed internally; not marketed |
| VALIDATED | Formula and lineage checked against ingested data |
| CERTIFIED | Trusted Ask Bhalo metric |
| DEPRECATED | Must not be used in new products |

Only **validated** and **certified** metrics are marketed as trusted.

## Required attributes for derived metrics

Formula, source metrics, time grain, aggregation rule, quality rules, lineage, version.

Forecast-error metrics are draft until Day-ahead / Pre-dispatch Totals are ingested and joinable to actuals. Ask Bhalo does not invent those calculations.

## Metrics intelligence matrix

`GET /api/v1/metrics` returns, for each metric:

definition, unit, grains, publisher, source datasets (active vs planned), source fields, canonical elements, transformations, formula, products, API endpoints, quality rules, glossary terms, related metrics, owner, certification, **current product version**, **metric health**, **source health**, freshness, completeness, last successful calculation, lineage status, known limitations.

UI: Metrics, and Governance → Metrics. Detail health: `GET /api/v1/metrics/{metric_slug}/health`.
