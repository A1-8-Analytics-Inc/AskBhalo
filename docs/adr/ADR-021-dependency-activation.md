# ADR-021 — Dependency activation vs relationship role

## Status

Accepted

## Context

Increment 02 assigned Real-time Totals `PRIMARY` even though it is not ingested. Role alone was used as criticality, so a planned primary source could theoretically fail the live product. FSA consumption, industrial load, and transmission tariff peaks were modelled as SUPPORTING/VALIDATION dependencies of Ontario Electricity Demand although they are different products in a family.

## Decision

A product–source link stores three independent facts:

* **role** — `PRIMARY | SUPPORTING | HISTORICAL | REFERENCE | VALIDATION | OPTIONAL`
* **dependency lifecycle** — `PLANNED | ACTIVE | DEPRECATED`
* **required_for_current_release** — boolean
* **relationship_kind** — `DEPENDENCY | RELATED`

Health uses a source only when lifecycle is ACTIVE, `required_for_current_release` is true, and relationship_kind is DEPENDENCY.

Real-time Totals remains semantically PRIMARY but is PLANNED and not required for the current BETA release. Hourly Ontario and Market Demand is the ACTIVE source for published actuals. FSA / industrial / tariff series are RELATED family members, not required Demand dependencies. Activating Real-time Totals later is a controlled product-version change.

## Consequences

Catalog intent (PRIMARY) is preserved without contaminating current operational health. Sister concepts stay visible in the graph without implying they are part of this product’s published contract.
