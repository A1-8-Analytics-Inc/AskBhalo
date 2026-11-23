# ADR-022 — Ephemeral public source capture

## Status
Accepted

## Context
Day-Ahead, Pre-dispatch, and Real-time Totals are published in a rolling public window of about 30 days. Later files do not replace the analytical value of earlier publisher artifacts.

## Decision
Treat these sources as `EPHEMERAL_PUBLIC_SOURCE` with `source_retention_type = ROLLING_WINDOW`. Capture every XML artifact in the public listing, including `_vN` filenames and unversioned dated files. Identity is `(source_dataset, filename, content_hash)`. Ask Bhalo never deletes a captured version because a newer file appeared. `no_longer_in_public_window_at` is set only when capture is running and a previously seen filename has left the listing.

## Consequences
Ask Bhalo can accumulate a longer archive than the publisher's public window. Capture must be scheduled (CLI `capture ephemeral-ieso`) because missed hours cannot be reconstructed from IESO after they roll off.
