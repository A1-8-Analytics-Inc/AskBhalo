"""Parse OEB RRR Access/Office-Data XML (dataroot records).

Live Wave 1 files use xmlns:od="urn:schemas-microsoft-com:officedata".
Record children are the published element names. Do not invent tags.
"""

from __future__ import annotations

import io
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Iterator

from data_platform.ingestion.sources.oeb.rrr_identity import publication_identity


def local_name(tag: str) -> str:
    return tag.split("}", 1)[-1]


@dataclass
class OebRrrRecord:
    record_tag: str
    fields: dict[str, str | None]
    source_file_identity: str = ""
    publication_folder: str = ""
    republication_sequence: int = 0


@dataclass
class OebRrrDocument:
    record_tag: str
    records: list[OebRrrRecord] = field(default_factory=list)
    field_names: tuple[str, ...] = ()


def iter_oeb_access_records(payload: bytes) -> Iterator[OebRrrRecord]:
    """Yield one record at a time. Suitable for multi-megabyte reliability files."""
    depth = 0
    record_tag = ""
    current: dict[str, str | None] = {}
    for event, elem in ET.iterparse(io.BytesIO(payload), events=("start", "end")):
        tag = local_name(elem.tag)
        if event == "start":
            depth += 1
            if depth == 2:
                record_tag = tag
                current = {}
            continue
        if depth == 3:
            text = (elem.text or "").strip()
            current[tag] = text if text != "" else None
        elif depth == 2 and current:
            yield OebRrrRecord(record_tag=record_tag, fields=dict(current))
            current = {}
        depth -= 1
        elem.clear()


def parse_oeb_access_xml(payload: bytes, *, source_url: str = "") -> OebRrrDocument:
    identity = publication_identity(source_url)
    records: list[OebRrrRecord] = []
    names: list[str] = []
    record_tag = "unknown"
    for record in iter_oeb_access_records(payload):
        record_tag = record.record_tag
        record.source_file_identity = identity.source_file_identity
        record.publication_folder = identity.publication_folder
        record.republication_sequence = identity.republication_sequence
        if not names:
            names = list(record.fields)
        records.append(record)
    return OebRrrDocument(record_tag=record_tag, records=records, field_names=tuple(names))


def parse_number(value: str | None) -> float | None:
    if value is None or value == "":
        return None
    text = str(value).replace(",", "").strip()
    try:
        return float(text)
    except ValueError:
        return None


def parse_year(value: str | None) -> int | None:
    number = parse_number(value)
    if number is None:
        return None
    year = int(number)
    if 1990 <= year <= 2100:
        return year
    return None
