from data_platform.storage.base import ObjectStorage, StoredObject, utc_path_parts
from data_platform.storage.filesystem import FilesystemStorage


def get_storage(root, backend: str = "filesystem") -> ObjectStorage:
    if backend != "filesystem":
        raise ValueError(
            f"Storage backend '{backend}' is not implemented in Increment 01. "
            "The ObjectStorage interface is the extension point for S3, Azure Blob, or R2."
        )
    return FilesystemStorage(root)


__all__ = ["ObjectStorage", "StoredObject", "utc_path_parts", "FilesystemStorage", "get_storage"]
