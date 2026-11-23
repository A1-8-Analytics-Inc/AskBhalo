"""OEB blank-to-zero and publisher-transformation helpers.

A published 0 is retained as 0. Ask Bhalo does not convert it to NULL.
Publisher-imputed zeros are not claimed as reported zeros.
"""

from __future__ import annotations

REPORTED_VALUE = "REPORTED_VALUE"
PUBLISHER_IMPUTED_ZERO = "PUBLISHER_IMPUTED_ZERO"
ASK_BHALO_IMPUTED = "ASK_BHALO_IMPUTED"
UNKNOWN_ZERO_ORIGIN = "UNKNOWN_ZERO_ORIGIN"
NOT_APPLICABLE = "NOT_APPLICABLE"

SOURCE_PUBLISHER_TRANSFORMATION = "SOURCE_PUBLISHER_TRANSFORMATION"
ASK_BHALO_TRANSFORMATION = "ASK_BHALO_TRANSFORMATION"


def classify_published_zero(*, publisher_blank_to_zero: bool, ask_bhalo_imputed: bool = False) -> str:
    if ask_bhalo_imputed:
        return ASK_BHALO_IMPUTED
    if publisher_blank_to_zero:
        return UNKNOWN_ZERO_ORIGIN
    return REPORTED_VALUE


def preserve_numeric(value, *, publisher_blank_to_zero: bool = False):
    """Return the published number. Never invent NULL for a published zero."""
    if value is None:
        return None
    if value == 0 or value == 0.0:
        return 0
    return value


def zero_claim_is_reported(status: str) -> bool:
    return status == REPORTED_VALUE
