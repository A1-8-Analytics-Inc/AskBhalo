# Data flow

```text
IESO public CSV
    → SourceAdapter.fetch()
    → SHA-256 + immutable raw write (or duplicate pointer)
    → validate_source()          # schema gate
    → parse()                    # retain source columns
    → standardize()              # types, EST intervals, record reference
    → QualityEngine              # demand rules + temporal completeness states
    → std_ieso_demand_hourly     # valid unique grains after parse
    → dq_record_fates            # rejected / duplicate / unstandardizable rows
    → cur_energy_electricity_demand_hourly   # only if no critical quality failure
    → daily / monthly / annual derived tables
    → completeness + health + lineage + transformation runs
    → FastAPI + CSV/Parquet download + product page
```

## Source

The Source Registry describes the publisher (IESO) and the dataset (`hourly_ontario_market_demand`). It is not the data.

## Raw

Path convention:

```text
raw/ieso/hourly_ontario_market_demand/YYYY/MM/DD/<utc-timestamp>_<sha256>.csv
```

If the same bytes are seen again, Ask Bhalo records a new ingestion pointing at the existing artifact. The file is never overwritten.

## Standardized

Source-specific. Column names and IESO hour-ending conventions are still visible, but types and timestamps are normalized. This zone is not a consumer API.

## Curated

The Ontario Electricity Demand product. Stable grain: one row per Ontario geography, market date, and hour ending. Measures are `ontario_demand_mw` and `market_demand_mw`. Derived grains are computed from this table, not from raw files.

## API

Reads curated tables only. Downloads are generated from curated rows and carry product metadata. Raw source files are not exposed.
