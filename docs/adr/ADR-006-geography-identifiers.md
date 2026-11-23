# ADR-006 — Geography identifiers

## Status

Accepted

## Context

Ontario electricity demand must resolve to a stable geography without inventing an irreversible identifier scheme.

## Decision

Ask Bhalo geography IDs use a documented URN-like pattern:

```text
bhalo:geo:<country>[:<subdivision>[:<type>:<code>]]
```

Increment 01 seeds:

* `bhalo:geo:ca` — Canada
* `bhalo:geo:ca:on` — Ontario

The scheme is **deliberately reversible by documentation**, not by encoding magic. Future types (CSD, FED, FSA, energy zone) will extend the same pattern. Changing the pattern is a breaking reference-data change and requires a new ADR.

Observation IDs are UUID5 values in namespace `9c2c1e2a-7f4d-4c3b-9a1e-0b8f6d5e4c3b` from:

```text
{bhalo_id}|{market_date}|{hour_ending}
```

## Consequences

External consumers can treat `bhalo:geo:ca:on` as stable. Internal UUID keys remain join keys; `bhalo_id` is the public geographic identifier.
