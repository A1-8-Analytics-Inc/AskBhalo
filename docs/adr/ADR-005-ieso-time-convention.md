# ADR-005 — IESO demand time convention

## Status

Accepted

## Context

IESO hour-ending 1–24 must be converted to interval timestamps. Ontario observes DST. Using `America/Toronto` naively would create 23-hour spring days and 25-hour fall days.

Inspection of `PUB_Demand_2025.csv` shows **24 hours on both 2025-03-09 and 2025-11-02**.

## Decision

Interpret IESO Hourly Ontario and Market Demand hours as **Eastern Standard Time (UTC−5) year-round**.

* HE 1 → 00:00–01:00 EST
* HE 24 → 23:00–00:00 next calendar date EST

Store `timezone = EST`. Do not convert through DST-aware local civil time for this source.

## Consequences

UTC intervals are contiguous and one hour long every day, including DST transitions. Analysts comparing to wall-clock Toronto time must apply DST themselves. This is documented on the product contract.

Post-Increment-02 audit (2026-08-25): `PUB_Demand_2025.csv` has 24 hours on 2025-03-09 and 2025-11-02. The 2025 8,759-row year is missing **2025-05-01 HE01**, which is a publisher omission (not DST). Year-round EST remains the correct interpretation. Do not rewrite timestamps.
