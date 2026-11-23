from __future__ import annotations

import hashlib
import uuid

BHALO_OBSERVATION_NAMESPACE = uuid.UUID("9c2c1e2a-7f4d-4c3b-9a1e-0b8f6d5e4c3b")


def sha256_hex(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def schema_fingerprint(header_line: str) -> str:
    normalized = ",".join(part.strip().lower() for part in header_line.split(","))
    return sha256_hex(normalized.encode("utf-8"))


def observation_id(geography_bhalo_id: str, market_date_iso: str, hour_ending: int) -> uuid.UUID:
    """Stable observation identity derived from the product natural key.

    Documented in ADR-006. Changing the namespace or key format is a breaking change.
    """
    material = f"{geography_bhalo_id}|{market_date_iso}|{hour_ending}"
    return uuid.uuid5(BHALO_OBSERVATION_NAMESPACE, material)


def forecast_observation_id(
    report_version_id: str,
    metric_slug: str,
    market_date_iso: str,
    hour_ending: int,
) -> uuid.UUID:
    material = f"{report_version_id}|{metric_slug}|{market_date_iso}|{hour_ending}"
    return uuid.uuid5(BHALO_OBSERVATION_NAMESPACE, material)


def realtime_observation_id(report_version_id: str, interval_number: int) -> uuid.UUID:
    material = f"{report_version_id}|interval|{interval_number}"
    return uuid.uuid5(BHALO_OBSERVATION_NAMESPACE, material)
