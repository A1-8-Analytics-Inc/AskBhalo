# ADR-019 — Test database isolation

## Status

Accepted

## Context

Increment 01/02 integration tests used the developer `askbhalo` database and could overwrite overlapping curated dates.

## Decision

Pytest always targets `askbhalo_test` (`postgresql+psycopg://askbhalo:askbhalo@localhost:5432/askbhalo_test`).

* `tests/conftest.py` sets `DATABASE_URL` before Settings is constructed.
* The test database is created if missing.
* Tables are truncated with CASCADE at the start of each integration test.
* The process-global SQLAlchemy engine can be reset.

Developers do not re-ingest production/dev data after running tests. Docker Compose creates `askbhalo_test` on a fresh volume via `db/init/01-create-test-db.sql`.

## Consequences

The normal developer dataset in `askbhalo` is never mutated by the test suite.
