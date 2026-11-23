# ADR-020 — Product health, coverage, and maturity are distinct

## Status

Accepted

## Context

Increment 02 stored Ontario Electricity Demand as a composed product with five planned child assets. Product health was set to `PARTIAL` because those assets were unpublished. That mixed contract completeness with operational trust. A usable BETA actuals product looked unhealthy.

## Decision

Three separate attributes:

* **Product maturity** — `DRAFT | ALPHA | BETA | GA | DEPRECATED`. Current Ontario Electricity Demand is **BETA**.
* **Product coverage** — `MINIMAL | BASELINE | PARTIAL | EXTENDED | TARGET_COMPLETE`. Current published scope (hourly actuals plus derived actual-demand metrics) is **BASELINE**. Forecast assets, when activated, move coverage toward EXTENDED / TARGET_COMPLETE.
* **Product health** — `healthy | degraded | stale | failed | unknown`. Operational trust of the *current published contract only*.

Only **ACTIVE** curated assets with `in_current_contract=true` may affect product health. **PLANNED** assets never degrade health. `EXPECTED_PARTIAL` never degrades health. Coverage is not a health status.

## Consequences

Consumers can use BETA actuals while forecasts remain planned. Steward UI shows maturity, coverage, and health as separate fields.
