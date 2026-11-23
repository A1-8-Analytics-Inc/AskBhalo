# Source mapping — Ontario Electricity Demand

Do not flatten incompatible grains.

```text
Ontario Electricity Demand
├── System Demand Actuals          ACTUAL     hour
├── Demand Forecasts (DA / PD)     FORECAST   issue × target hour
├── FSA Consumption                ACTUAL     FSA × hour, kWh
├── Industrial Demand              ACTUAL     sector × month
├── Peak System Demand             PRELIMINARY/FINAL  month
├── Demand Metrics
└── Demand Metadata
```

## Mapped IESO sources

See `docs/governance/data-product-source-matrix.md`.

Real-time Totals is the intended operational PRIMARY source (PLANNED; not ingested in BETA). The ingested 2002–present Demand CSV is the ACTIVE HISTORICAL continuation currently populating System Demand Actuals. Day-ahead and Pre-dispatch Totals are future-scope SUPPORTING forecasts. FSA consumption, industrial load, and tariff peaks are RELATED family concepts, not required dependencies of this BETA release.

Dataset-to-dataset edges (not equivalence):

* Real-time Totals ACTUAL_COUNTERPART_OF Day-ahead Totals
* Real-time Totals ACTUAL_COUNTERPART_OF Pre-dispatch Totals
* Historical Demand HISTORICAL_CONTINUATION_OF Real-time Totals
* FSA Consumption RELATED_TO system demand
* Industrial Load COMPONENT_CONTEXT_FOR system demand
