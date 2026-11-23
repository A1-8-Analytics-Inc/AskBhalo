# Ontario Electricity Demand

Working identifier: `energy.ontario.electricity_demand`  
Contract version: `1.0.0`

Hourly Ontario electricity demand and market demand, sourced from the IESO Hourly Ontario and Market Demand report, published as a governed Ask Bhalo product.

## What one row means

One curated hourly row is Ontario’s system demand for a single IESO market hour (hour ending 1–24 on a market date), in megawatts, with explicit EST interval timestamps and UTC equivalents.

## Interfaces

* Product page: `/data-products/energy.ontario.electricity_demand`
* API: `GET /api/v1/energy/ontario/demand/hourly`
* Daily / monthly / annual derived grains
* CSV and Parquet download from the curated table

## Documents in this folder

* `product-brief.md` — problem, users, JTBD, success metrics
* `data-contract.yaml` — machine-readable consumer contract
* This README — operator-facing summary

## Formulas (derived grains)

Each hourly observation is a one-hour interval, so:

```text
energy_mwh = demand_mw × 1 hour
daily_avg_mw = mean(hourly demand_mw)
daily_peak_mw = max(hourly demand_mw)
daily_min_mw  = min(hourly demand_mw)
daily_peak_hour = hour_ending of the first maximum Ontario demand
monthly/annual statistics use the same functions over the period
year-over-year = current period metric − same period last year
```

Year-over-year fields are null when the prior period is absent.

## Completeness and health

Time convention: IESO hour-ending 1–24 is interpreted as Eastern Standard Time (UTC−5) year-round (ADR-005). The 2025 DST dates still have 24 hours. **2025-05-01 HE01 is missing from the IESO source file** (`SOURCE_MISSING`); Ask Bhalo does not impute it.

* Completeness states: COMPLETE, EXPECTED_PARTIAL, SOURCE_LAG, PROCESSING_LAG, MISSING, UNKNOWN (ADR-015).
* An open current market day is EXPECTED_PARTIAL and does not degrade product health.
* Product maturity is BETA. Product coverage is BASELINE. Product health is operational trust of the published actuals contract only (ADR-020, ADR-021). Planned assets never degrade health.
* Quality origin: SOURCE vs BHALO (ADR-016).
* Reconciliation: `GET /api/v1/data-products/energy.ontario.electricity_demand/reconciliation`.
* Health: `GET /api/v1/data-products/energy.ontario.electricity_demand/health`.
