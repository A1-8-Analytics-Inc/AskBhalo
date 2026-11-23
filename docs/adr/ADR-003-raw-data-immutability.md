# ADR-003 — Raw data immutability

## Status

Accepted

## Context

Public sources revise files. If Ask Bhalo overwrites bytes, lineage and reproducibility collapse.

## Decision

* Every successful retrieval is SHA-256 hashed.
* Bytes are written to a content-addressed path under `raw/...`.
* `put_if_absent` never overwrites a different payload at the same key.
* If the hash already exists, a new ingestion record points at the existing artifact.

## Consequences

Disk use grows with unique source versions, not with identical daily polls. Audit history is complete even when physical storage is deduplicated.
