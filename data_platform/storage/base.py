from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass(frozen=True)
class StoredObject:
    key: str
    size_bytes: int
    content_hash: str
    already_existed: bool


class ObjectStorage(ABC):
    """Backend-agnostic object storage. Local FS now; S3/R2/Azure later."""

    @abstractmethod
    def exists(self, key: str) -> bool: ...

    @abstractmethod
    def put_if_absent(self, key: str, payload: bytes, *, content_type: str | None = None) -> StoredObject: ...

    @abstractmethod
    def get(self, key: str) -> bytes: ...

    @abstractmethod
    def uri(self, key: str) -> str: ...


def utc_path_parts(retrieved_at: datetime) -> tuple[str, str, str]:
    utc = retrieved_at.astimezone(timezone.utc) if retrieved_at.tzinfo else retrieved_at.replace(tzinfo=timezone.utc)
    return f"{utc.year:04d}", f"{utc.month:02d}", f"{utc.day:02d}"
