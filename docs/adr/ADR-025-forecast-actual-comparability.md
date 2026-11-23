# ADR-025 — Forecast / actual comparability

## Status
Accepted

## Context
Day-Ahead and Pre-dispatch Totals publish Total Load (and Total Energy, losses, operating reserve). Historical actuals and Real-time Totals publish Ontario Demand. Live samples show Total Load ≠ ONTARIO DEMAND in the same Real-time interval.

## Decision
`MetricComparability` is required before forecast-error publication. Eligible statuses: `EXACTLY_COMPARABLE`, or `COMPARABLE_WITH_TRANSFORMATION` with `transformation_approved = true`. Total Load vs Ontario Demand is `APPROXIMATELY_COMPARABLE`. Error metrics remain DRAFT. Alignment rows may exist for overlay with `error_publishable = false`.

## Consequences
The product can show forecast vs actual as an investigative overlay without certifying accuracy metrics.
