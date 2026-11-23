# Forecast model — Ontario Electricity Demand

Canonical table: `cur_forecast_observations`

Grain:

- Day-Ahead: forecast report/version × target market hour
- Pre-dispatch: forecast issue/run × target market hour

Dimensions: issue timestamp, target market date, hour ending, EST interval start/end, horizon minutes/hours, metric, value.

The forecast value ingested from Totals reports is **Total Load**, not Ontario Demand. See `docs/governance/forecast-comparability.md`.
