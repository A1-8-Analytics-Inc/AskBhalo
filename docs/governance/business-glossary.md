# Business glossary

The glossary is first-class metadata (`sem_glossary_terms`), not a markdown appendix.

## Distinction

| Layer | Question |
| --- | --- |
| Source field | What column did the publisher emit? |
| Canonical data element | What technical concept is that column? |
| Glossary term | What business concept does it represent? |

Ontario Demand, Market Demand, Electricity Consumption, and Forecast Demand are different terms. They must not be collapsed because they share the word “demand”.

## Source vs canonical

Every governed term stores:

* **Source definition** — what IESO (or another authority) says
* **Ask Bhalo canonical definition** — the normalized meaning used in products and metrics

They are allowed to differ. When they do, the difference is explicit.

## Synonyms

Mappings are typed:

`EXACT`, `CLOSE`, `BROADER`, `NARROWER`, `RELATED`, `LEGACY_TERM`, `ABBREVIATION`

Examples:

* Ontario Load → Ontario Demand (`LEGACY_TERM`)
* Power Demand → Electricity Demand (`CLOSE`, not exact)
* FSA → Forward Sortation Area (`ABBREVIATION`)
* OR → Operating Reserve (`ABBREVIATION`) — never Ontario

## Seeded energy terms

Ontario Demand, Market Demand, Electricity Demand, Electricity Consumption, Load, Hourly Demand, Peak Demand, System Demand, Forecast Demand, Day-Ahead Demand, Pre-Dispatch Demand, Real-Time Demand, Available Energy, Operating Reserve, System Losses, Forward Sortation Area, Industrial Load, Customer Class, Generator Output, Generator Capability, Fuel Type, Locational Marginal Price, Ontario Zonal Price, Intertie, Imports, Exports, Transmission Constraint, System Adequacy.

Governance / quality terms: Data Freshness, Data Completeness, Source Lag, Processing Lag, Expected Partial Period, Closed Reporting Period, Missing Observation, Product Health, Dataset Health, Metric Health.

UI: Governance → Glossary.
API: `GET /api/v1/governance/glossary` and `GET /api/v1/governance/glossary/resolve?q=`.
