from __future__ import annotations

from pathlib import Path

from data_platform.exceptions import RawStorageError
from data_platform.hashing import sha256_hex
from data_platform.storage.base import ObjectStorage, StoredObject


class FilesystemStorage(ObjectStorage):
    """Immutable filesystem backend. Writes never overwrite existing keys."""

    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        if key.startswith("/") or ".." in Path(key).parts:
            raise RawStorageError(f"Illegal storage key: {key}")
        return self.root / key

    def exists(self, key: str) -> bool:
        return self._path(key).is_file()

    def put_if_absent(self, key: str, payload: bytes, *, content_type: str | None = None) -> StoredObject:
        path = self._path(key)
        digest = sha256_hex(payload)
        if path.exists():
            existing = path.read_bytes()
            if sha256_hex(existing) != digest:
                raise RawStorageError(
                    f"Refusing to overwrite raw key {key}: existing content hash differs."
                )
            return StoredObject(
                key=key,
                size_bytes=len(existing),
                content_hash=digest,
                already_existed=True,
            )
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(path.suffix + ".tmp")
            tmp.write_bytes(payload)
            tmp.replace(path)
        except OSError as exc:
            raise RawStorageError(f"Failed to persist raw artifact {key}: {exc}") from exc
        return StoredObject(
            key=key,
            size_bytes=len(payload),
            content_hash=digest,
            already_existed=False,
        )

    def get(self, key: str) -> bytes:
        path = self._path(key)
        if not path.is_file():
            raise RawStorageError(f"Raw artifact not found: {key}")
        return path.read_bytes()

    def uri(self, key: str) -> str:
        return self._path(key).as_uri()
