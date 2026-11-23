# ADR-023 — Forecast canonical model

## Status
Accepted

## Context
Day-Ahead and Pre-dispatch Totals are forecasts. They must not be stored as actual Ontario Demand. Pre-dispatch produces several forecasts for the same target hour.

## Decision
Canonical grain is `source_report_version × metric × target market date × hour ending`. Each row stores `forecast_issue_timestamp`, `target_interval_start/end`, and `forecast_horizon = target_interval_start − issue`. Forecast type is `DAY_AHEAD` or `PRE_DISPATCH`. The published forecast measure from these reports is IESO **Total Load**, not Ontario Demand.

Day-Ahead and Pre-dispatch assets remain separate tables/filters. A unified consumer view is an overlay, not a flattened grain.

## Consequences
Multiple pre-dispatch runs for one target hour are preserved. Horizon is a continuous quantity; buckets are presentation only.
