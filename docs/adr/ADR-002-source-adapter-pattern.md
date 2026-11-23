# ADR-002 — Source adapter pattern

## Status

Accepted

## Context

Increment 01 implements IESO demand, but the platform must later ingest OEB, CER, NRCan, Statistics Canada, CMHC, CanadaBuys, Ontario Open Data, and selected municipal sources.

## Decision

Every publisher integration implements `SourceAdapter`:

```text
discover / fetch / validate_source / parse / standardize / get_metadata
```

The first implementation is `IESODemandAdapter`. Future adapters must not inherit IESO-specific types or time conventions from that class.

Adapters are registered by key in `data_platform.orchestration.pipeline.ADAPTERS`.

## Consequences

New sources are additive. Shared concerns (raw storage, quality engine, lineage, registry) stay in the platform core.
