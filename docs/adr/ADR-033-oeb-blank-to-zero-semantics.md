# ADR-033 — OEB blank-to-zero semantics

## Status

Accepted

## Decision

When OEB states blanks were populated with zeros, published zeros are `UNKNOWN_ZERO_ORIGIN`. Ask Bhalo does not convert them to NULL and does not label them `REPORTED_VALUE`.
