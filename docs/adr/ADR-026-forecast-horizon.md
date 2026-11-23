# ADR-026 — Forecast horizon

## Status
Accepted

## Context
"Day ahead" is a report family, not a temporal key. Pre-dispatch revises the same target hour at shrinking horizons.

## Decision
Horizon is `target_interval_start − forecast_issue_timestamp`, stored as minutes and hours. CreatedAt without a timezone is interpreted as EST (ADR-005) unless IESO documents otherwise. Analytical buckets (24h+, 12–24h, …) are presentation over the continuous horizon.

## Consequences
Accuracy-by-horizon analysis does not require recoding issue labels.
