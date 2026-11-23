# ADR-014 — Composed data-product architecture

## Status

Accepted

## Context

Ontario demand, market demand, day-ahead load forecasts, FSA kWh consumption, industrial NAICS load, and tariff peaks cannot share one grain. Flattening them would destroy meaning.

## Decision

Ontario Electricity Demand (`energy.ontario.electricity_demand`) is a composed product. Child assets keep their grains and measurement types (ACTUAL, FORECAST, PRELIMINARY, FINAL). Parent and child data contracts are separate YAML files.

## Consequences

Child assets keep distinct grains. Product health is operational trust of the current published contract (ADR-020), not a count of planned assets. Forecasts remain future scope; FSA consumption, industrial load, and tariff peaks are related family concepts (ADR-021).
