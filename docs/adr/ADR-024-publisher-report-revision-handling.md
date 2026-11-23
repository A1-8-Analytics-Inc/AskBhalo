# ADR-024 — Publisher report revision handling

## Status
Accepted

## Context
IESO exposes `PUB_*_YYYYMMDD.xml` and `PUB_*_YYYYMMDD_vN.xml` (and hour-stamped Real-time files). `_v1` is not proven later than the unversioned file.

## Decision
`SourceReportVersion` stores filename, publisher_version (nullable), CreatedAt, and content hash. Latest-known version in a filename stem is the row with the latest `report_created_at`, then `retrieved_at`. Filename `_vN` is metadata, not ordering.

Publisher file revisions are distinct from successive Pre-dispatch forecast runs. A new CreatedAt for the same target hours is a forecast run even when it is also a new file version.

## Consequences
Supersession chains are timestamp-driven. Raw artifacts are never collapsed.
