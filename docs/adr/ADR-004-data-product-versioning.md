# ADR-004 — Data product versioning

## Status

Accepted

## Context

Three notions of “version” are easy to conflate: what the publisher issued, what code processed it, and what consumers contracted for.

## Decision

Ask Bhalo distinguishes:

| Version | Identity | When it changes |
| --- | --- | --- |
| Source | Content hash (+ IESO `Created at` when present) | Whenever source bytes change |
| Pipeline | `PIPELINE_VERSION` (semver) | When transformation implementation changes |
| Data product | `DATA_PRODUCT_VERSION` (semver) | When the consumer contract changes |

A pipeline fix that does not change grain, fields, units, or time convention does **not** bump the product version.

Breaking product changes require a major version and an updated `data-contract.yaml`.

## Consequences

Consumers can pin `1.0.0` while Ask Bhalo iterates ingestion internals at `0.x`.
