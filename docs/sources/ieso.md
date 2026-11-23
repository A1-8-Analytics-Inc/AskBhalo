# IESO — Hourly Ontario and Market Demand

## Publisher

| Field | Value |
| --- | --- |
| Name | Independent Electricity System Operator |
| Slug | `ieso` |
| Jurisdiction | Ontario |
| Type | Provincial agency |
| Homepage | https://www.ieso.ca |
| Discovery page | https://www.ieso.ca/Power-Data/Data-Directory |

## Dataset

| Field | Value |
| --- | --- |
| Name | Hourly Ontario and Market Demand |
| Slug | `hourly_ontario_market_demand` |
| Current file | https://reports-public.ieso.ca/public/Demand/PUB_Demand.csv |
| Historical file | https://reports-public.ieso.ca/public/Demand/PUB_Demand_{year}.csv |
| Range | 2002–present (this product; 1994–2002 exists as a separate archive and is not ingested in Increment 01) |
| Format | CSV |
| Access | HTTP GET |
| Expected refresh | Daily (current-year file typically rewritten in the morning Eastern time) |

## File layout

Observed header:

```text
Hourly Demand Report,,,
Created at YYYY-MM-DD HH:MM:SS,,,
For YYYY,,,
Date,Hour,Market Demand,Ontario Demand
```

Columns:

* `Date` — market date `YYYY-MM-DD`
* `Hour` — hour ending `1`–`24`
* `Market Demand` — integer megawatts
* `Ontario Demand` — integer megawatts

## Measure semantics

Ask Bhalo does not invent definitions. IESO publishes two series:

* **Ontario Demand** — electricity withdrawn from the IESO-controlled grid to serve Ontario load (including losses). Exports are not included.
* **Market Demand** — Ontario Demand plus export schedules (energy leaving Ontario through the IESO-administered market).

## Time semantics

The annual files contain **24 hours on DST transition dates**. That is inconsistent with America/Toronto wall time (23 hours in spring, 25 in fall). Ask Bhalo therefore interprets hour-ending as **Eastern Standard Time (UTC−5) year-round**.

See `docs/adr/ADR-005-ieso-time-convention.md`.

## Retrieval

* `--year YYYY` downloads `PUB_Demand_YYYY.csv`
* `--current` downloads `PUB_Demand.csv` (year-to-date, updated daily)

Versioned siblings such as `PUB_Demand_2025_v396.csv` are treated as IESO internal snapshots and are not the primary retrieval target.

## Caveats

* Current-year values can be revised on later IESO publications. Ask Bhalo upserts the curated grain when a newer valid file arrives.
* Historical complete years are generally stable.
* **2025-05-01 HE01 is missing from `PUB_Demand_2025.csv`.** Source row 2884 is 2025-04-30 HE24; row 2885 is 2025-05-01 HE02. Classification: `SOURCE_MISSING`. Ask Bhalo does not impute the MW value. The gap is stored in `dq_missing_observations`.
* An open current market day is `EXPECTED_PARTIAL`, not missing data.
* Source lag (publisher behind cadence) is distinct from processing lag (Ask Bhalo PROCESSING_LAG).
* December 2001 is missing from the 1994–2002 archive; that archive is out of Increment 01 scope.
* Demand is published in MW. Converting to MWh is valid only because each row is a one-hour interval.
* Licence and terms remain IESO’s. This product is a governed derivative with lineage back to the source file hash.
