# ADR-027 — Forecast error sign convention

## Status
Accepted

## Context
Signed error must be interpretable as over- vs under-forecast.

## Decision
`forecast_error_mw = forecast − actual`. Positive = over-forecast. Negative = under-forecast. Percentage error is not published while the denominator (actual MW near zero) is unsafe and comparability is uncertified.

## Consequences
Bias, MAE, and RMSE remain DRAFT until comparability allows publication of the signed error series.
