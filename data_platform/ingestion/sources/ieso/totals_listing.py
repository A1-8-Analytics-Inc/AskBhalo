"""IESO public report directory listing and publisher filename grammar."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from html.parser import HTMLParser
from urllib.parse import unquote, urljoin

LISTING_HREF = re.compile(r'href=["\']([^"\']+)["\']', re.I)
FILENAME_RE = re.compile(
    r"^(?P<prefix>PUB_(?:DATotals|PredispTotals|RealtimeTotals))"
    r"(?:_(?P<datestamp>\d{8})(?P<hour>\d{2})?)?"
    r"(?:_v(?P<version>\d+))?"
    r"\.(?P<ext>xml|csv)$",
    re.I,
)


@dataclass(frozen=True)
class ListedArtifact:
    filename: str
    url: str
    prefix: str
    ext: str
    datestamp: date | None
    hour_ending: int | None
    publisher_version: int | None
    filename_stem: str
    artifact_kind: str
    is_current_pointer: bool


def parse_publisher_filename(filename: str) -> ListedArtifact | None:
    name = filename.rsplit("/", 1)[-1]
    match = FILENAME_RE.match(name)
    if match is None:
        return None
    datestamp = None
    if match.group("datestamp"):
        raw = match.group("datestamp")
        datestamp = date(int(raw[0:4]), int(raw[4:6]), int(raw[6:8]))
    hour = int(match.group("hour")) if match.group("hour") else None
    version = int(match.group("version")) if match.group("version") else None
    prefix = match.group("prefix")
    ext = match.group("ext").lower()
    is_pointer = datestamp is None
    if is_pointer:
        stem = prefix
        kind = "CURRENT_POINTER"
    elif version is None:
        stem = f"{prefix}_{match.group('datestamp')}{match.group('hour') or ''}"
        kind = "DATED_UNVERSIONED"
    else:
        stem = f"{prefix}_{match.group('datestamp')}{match.group('hour') or ''}"
        kind = "DATED_VERSIONED"
    return ListedArtifact(
        filename=name,
        url="",
        prefix=prefix,
        ext=ext,
        datestamp=datestamp,
        hour_ending=hour,
        publisher_version=version,
        filename_stem=stem,
        artifact_kind=kind,
        is_current_pointer=is_pointer,
    )


def parse_report_directory(html: str, base_url: str) -> list[ListedArtifact]:
    """Parse an IESO public report directory listing. Prefer XML for structured capture."""
    seen: dict[str, ListedArtifact] = {}
    for href in LISTING_HREF.findall(html):
        href = unquote(href.split("?")[0])
        name = href.rsplit("/", 1)[-1]
        parsed = parse_publisher_filename(name)
        if parsed is None:
            continue
        url = href if href.startswith("http") else urljoin(base_url.rstrip("/") + "/", name)
        seen[name] = ListedArtifact(
            filename=parsed.filename,
            url=url,
            prefix=parsed.prefix,
            ext=parsed.ext,
            datestamp=parsed.datestamp,
            hour_ending=parsed.hour_ending,
            publisher_version=parsed.publisher_version,
            filename_stem=parsed.filename_stem,
            artifact_kind=parsed.artifact_kind,
            is_current_pointer=parsed.is_current_pointer,
        )
    items = list(seen.values())
    items.sort(key=lambda item: (item.filename, item.publisher_version or -1))
    return items


def xml_artifacts(items: list[ListedArtifact], *, current_only: bool = False) -> list[ListedArtifact]:
    selected = [item for item in items if item.ext == "xml"]
    if current_only:
        pointers = [item for item in selected if item.is_current_pointer]
        return pointers or selected[:1]
    return selected


class _HrefParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.hrefs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "a":
            return
        for key, value in attrs:
            if key.lower() == "href" and value:
                self.hrefs.append(value)
