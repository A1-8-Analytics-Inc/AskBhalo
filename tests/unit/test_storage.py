from pathlib import Path

from data_platform.hashing import sha256_hex
from data_platform.storage.filesystem import FilesystemStorage


def test_put_if_absent_does_not_overwrite(tmp_path: Path):
    storage = FilesystemStorage(tmp_path)
    first = storage.put_if_absent("raw/demo.csv", b"alpha")
    second = storage.put_if_absent("raw/demo.csv", b"alpha")
    assert first.already_existed is False
    assert second.already_existed is True
    assert storage.get("raw/demo.csv") == b"alpha"
    assert first.content_hash == sha256_hex(b"alpha")


def test_conflicting_hash_at_same_key_raises(tmp_path: Path):
    storage = FilesystemStorage(tmp_path)
    storage.put_if_absent("raw/demo.csv", b"alpha")
    try:
        storage.put_if_absent("raw/demo.csv", b"beta")
        raised = False
    except Exception:
        raised = True
    assert raised
