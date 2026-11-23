# Product brief — Ontario Electricity Demand

Ask Bhalo's first commercial product for Ontario electricity. Increment 02 redefines it as a **composed** bundle of governed datasets and metrics, not a single table.

Identifier: `energy.ontario.electricity_demand`

## Problem

Analysts, data scientists, and application developers repeatedly hunt down IESO demand CSVs, interpret hour-ending conventions, and rebuild the same cleaning steps. There is no stable, documented, historically versioned Ontario demand dataset they can share.

## Target users

* Analysts who need a clean Ontario demand series
* Data scientists who need consistent history for modelling
* Developers who need programmatic access without depending on IESO file layout
* Future Ask Bhalo intelligence products
* Later: ConstituencyOS and other applications, via the product contract — not via this pipeline’s internals

## Job to be done

When I need Ontario electricity-demand history, I want one clean, documented and stable dataset with source lineage and consistent timestamps so that I can analyze or integrate the data without repeatedly engineering IESO source files.

## Sources

Mapped IESO Demand-family sources (catalogued; only the historical Demand CSV is ingested):

* Real-time Totals Report — PRIMARY, dependency lifecycle PLANNED, not required for current BETA
* Hourly Ontario and Market Demand (2002–present) — HISTORICAL, ACTIVE, required (ingested)
* Day-ahead Totals / Pre-dispatch Totals — SUPPORTING forecasts (future product scope, PLANNED)
* Hourly Electricity Consumption Data — RELATED family concept (Ontario Electricity Consumption)
* Industrial Load by Sector — RELATED family concept (Ontario Industrial Load)
* Transmission Tariff Peak System Demand — RELATED family concept (Ontario Transmission Peak Demand)

See `source-mapping.md`.

## Product grain

Composed. Child assets have distinct grains (hourly actuals, forecast issue × target hour, FSA × hour, sector × month, reporting month). Incompatible grains are not flattened.

## Metrics

* `ontario_electricity_demand` (MW)
* `market_demand` (MW)

Derived: daily/monthly/annual average, peak, minimum, peak hour (daily), and energy-equivalent MWh (`MW × 1 hour`).

## Quality expectations

Critical rules (schema, types, completeness of required fields, uniqueness, hour range, non-negative demand, referential integrity) must pass or the curated product is not updated.

Temporal completeness uses closed vs open reporting periods. An unfinished current day is `EXPECTED_PARTIAL`, not a missing-data failure. A closed year with a publisher gap (2025-05-01 HE01) is `MISSING` with `quality_origin=SOURCE`. Source lag is distinct from Ask Bhalo processing lag (`PROCESSING_LAG`).

## Freshness

Target: current-year source data reflected in the product within **36 hours** of IESO publication. The source file itself is typically updated once per day.

## Consumer interfaces

* REST API (`/api/v1/...`)
* CSV download
* Parquet download
* Product page (overview, data preview, metrics, quality, lineage, docs, API)

## Success metrics

* Successful scheduled ingestion rate
* Freshness SLA attainment
* Count of quality failures
* API usage
* Downloads
* Active consumers
* Repeat consumers

Increment 01 records the operational data needed for the first three; usage analytics are not instrumented yet.

## Known limitations

* Single source (IESO). No zonal demand, no ICI peaks, no 5-minute series.
* EST year-round timestamps, not America/Toronto wall clock.
* 2025-05-01 HE01 is absent from IESO `PUB_Demand_2025.csv` (`SOURCE_MISSING`). Not imputed.
* 1994–2002 IESO archive is not ingested.
* Current-year IESO revisions overwrite the curated grain (raw files remain).
* No authentication, quotas, or commercial packaging.
* Geography is Ontario-wide only.
