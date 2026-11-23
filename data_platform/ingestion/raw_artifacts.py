"""Content-addressed RawArtifact persistence.

Raw artifacts are immutable bytes. The same SHA256 is the same object.
A unique violation is therefore a reuse signal, not a capture failure.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from data_platform.models.source import RawArtifact
from data_platform.storage import utc_path_parts

CREATED = "CREATED"
REUSED = "REUSED"


def get_or_create_raw_artifact(
    session: Session,
    *,
    storage,
    dataset_id,
    ingestion_id,
    content_hash: str,
    payload: bytes,
    filename: str,
    source_url: str,
    content_type: str,
    storage_prefix: str,
    retrieved_at: datetime,
) -> tuple[RawArtifact, str]:
    """Lookup-or-insert by SHA256.

    Returns (artifact, CREATED|REUSED). Unique collisions roll back only the
    nested savepoint so the outer SQLAlchemy session stays usable.
    """
    existing = session.scalar(select(RawArtifact).where(RawArtifact.content_hash == content_hash))
    if existing is not None:
        existing.last_seen_publicly_at = retrieved_at
        return existing, REUSED

    year_part, month_part, day_part = utc_path_parts(retrieved_at)
    stamp = retrieved_at.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    safe_name = str(filename).replace("\\", "/").split("/")[-1] or "artifact.bin"
    # Include the content hash so two distinct payloads captured in the same
    # second (same publisher basename, different republication) never share a key.
    key = f"{storage_prefix}/{year_part}/{month_part}/{day_part}/{stamp}_{content_hash[:16]}_{safe_name}"
    stored = storage.put_if_absent(key, payload, content_type=content_type)
    artifact = RawArtifact(
        source_dataset_id=dataset_id,
        content_hash=content_hash,
        storage_path=stored.key,
        file_size_bytes=stored.size_bytes,
        original_filename=filename,
        source_url=source_url,
        content_type=content_type,
        first_seen_ingestion_id=ingestion_id,
        first_captured_at=retrieved_at,
        last_seen_publicly_at=retrieved_at,
        created_at=retrieved_at,
    )
    try:
        with session.begin_nested():
            session.add(artifact)
            session.flush()
        return artifact, CREATED
    except IntegrityError:
        if artifact in session:
            session.expunge(artifact)
        existing = session.scalar(select(RawArtifact).where(RawArtifact.content_hash == content_hash))
        if existing is None:
            raise
        existing.last_seen_publicly_at = retrieved_at
        return existing, REUSED
