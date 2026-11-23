"""Publication / republication identity for OEB RRR archive URLs.

Do not assume the current URL is the original annual publication.
Folders such as rrr/2024-2/ are first-class republication identity.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import PurePosixPath
from urllib.parse import unquote, urlparse


@dataclass(frozen=True)
class OebPublicationIdentity:
    source_url: str
    source_file_identity: str
    basename: str
    publication_folder: str
    republication_sequence: int
    reporting_year_hint: int | None


_FOLDER_RE = re.compile(r"^(?P<year>20\d{2})(?:-(?P<seq>\d+))?$")


def publication_identity(url: str) -> OebPublicationIdentity:
    text = (url or "").replace("\\", "/")
    parsed = urlparse(text if "://" in text else f"file:///{text.lstrip('/')}")
    path = unquote(parsed.path or text)
    posix = PurePosixPath(path)
    basename = posix.name or (url or "unknown")
    parts = [part for part in posix.parts if part not in {"/", "\\"}]
    folder = "root"
    sequence = 0
    year_hint = None
    parent = posix.parent.name if posix.parent else ""
    parent_match = _FOLDER_RE.match(parent) if parent else None
    if parent_match:
        folder = parent
        year_hint = int(parent_match.group("year"))
        sequence = int(parent_match.group("seq") or 1)
    elif "rrr" in parts:
        rrr_index = len(parts) - 1 - parts[::-1].index("rrr")
        if rrr_index + 1 < len(parts):
            maybe = parts[rrr_index + 1]
            if maybe != basename:
                folder = maybe
                match = _FOLDER_RE.match(maybe)
                if match:
                    year_hint = int(match.group("year"))
                    sequence = int(match.group("seq") or 1)
                else:
                    sequence = 1
    identity = f"{folder}/{basename}" if folder != "root" else basename
    return OebPublicationIdentity(
        source_url=url or "",
        source_file_identity=identity,
        basename=basename,
        publication_folder=folder,
        republication_sequence=sequence,
        reporting_year_hint=year_hint,
    )


def encode_oeb_url(url: str) -> str:
    """Encode path spaces without altering an already-encoded URL."""
    from urllib.parse import quote

    if "://" not in url:
        return quote(url, safe="/")
    scheme, rest = url.split("://", 1)
    host, _, path = rest.partition("/")
    return f"{scheme}://{host}/{quote(path, safe='/')}"
