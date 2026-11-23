# System overview

Ask Bhalo is a modular monolith for Canadian public **data products**.

Increment 01 implements one complete vertical: IESO Hourly Ontario and Market Demand → `energy.ontario.electricity_demand`.

## Design principles

1. **Product, not pipeline theatre.** The unit of delivery is a versioned data product with a contract.
2. **Source and product are different things.** A source dataset is what a publisher emits. A data product is what Ask Bhalo guarantees.
3. **Raw is immutable.** Every retrieval is hashed and stored. Duplicates are recorded, never overwritten.
4. **Adapters are the extension point.** New publishers implement `SourceAdapter`. They do not subclass IESO types.
5. **Quality gates publication.** Critical failures never reach the curated zone.
6. **Time is explicit.** IESO hour-ending semantics are documented and tested, not guessed.

## Logical zones

| Zone | Purpose | Increment 01 store |
| --- | --- | --- |
| Source | Publisher and dataset registry | `src_publishers`, `src_datasets` |
| Raw | Exact source bytes + ingestion audit | filesystem `storage/raw/...`, `src_raw_artifacts`, `src_ingestions` |
| Standardized | Typed, source-shaped records | `std_ieso_demand_hourly` |
| Curated | Consumer contract | `cur_energy_electricity_demand_*` |

## Runtime components

* **CLI** (`python -m data_platform.cli`) — seed and ingest
* **PostgreSQL** (PostGIS image; extension not required yet)
* **FastAPI** — versioned product API
* **Next.js** — catalog and product page

Cloud object storage, OpenTelemetry, and additional publishers are deferred. Interfaces exist so they can be added without a rewrite.

## Versioning

| Kind | What it means | Increment 01 value |
| --- | --- | --- |
| Source version | IESO file content (hash + `Created at`) | SHA-256 of bytes |
| Pipeline version | Transformation implementation | `0.1.0` |
| Data product version | Consumer contract | `1.0.0` |

Changing parser internals without changing the contract bumps pipeline version only.

## Identifier scheme

Geography uses `bhalo:geo:...` (see ADR-006). Observation IDs are UUID5 values derived from geography + market date + hour ending. Both schemes are documented so they are not irreversible accidents.
