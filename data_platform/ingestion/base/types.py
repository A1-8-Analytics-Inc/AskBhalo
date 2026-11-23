from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True)
class AdapterMetadata:
    adapter_id: str
    publisher_slug: str
    source_dataset_slug: str
    version: str
    description: str


@dataclass(frozen=True)
class FetchRequest:
    current: bool = False
    year: int | None = None
    local_path: str | None = None


@dataclass
class FetchResult:
    payload: bytes
    source_url: str
    original_filename: str
    retrieved_at: datetime
    content_type: str | None = None
    http_etag: str | None = None
    http_last_modified: str | None = None
    source_modified_at: datetime | None = None
    extra: dict = field(default_factory=dict)


@dataclass
class SourceValidationResult:
    ok: bool
    errors: list[str]
    warnings: list[str]
    header_line: str | None = None
    schema_fingerprint: str | None = None
    created_at_source: str | None = None
