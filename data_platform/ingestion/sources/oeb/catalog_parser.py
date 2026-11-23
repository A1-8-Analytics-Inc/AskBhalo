from __future__ import annotations

import re
from dataclasses import dataclass, field
from html import unescape
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag

from data_platform.hashing import sha256_hex

INVENTORY_URL = "https://www.oeb.ca/ontarios-energy-sector/open-data"
HOMEPAGE = "https://www.oeb.ca"
LICENCE_NAME = "Open Government Licence - Ontario"
LICENCE_URL = "https://www.ontario.ca/page/open-government-licence-ontario"
UNKNOWN = "unknown"

_FILE_EXT = {
    ".xml": "xml",
    ".xlsx": "xlsx",
    ".xls": "xls",
    ".csv": "csv",
    ".zip": "zip",
    ".kmz": "kmz",
    ".kml": "kml",
    ".json": "json",
    ".geojson": "geojson",
    ".pdf": "pdf",
}


@dataclass
class DiscoveredFile:
    url: str
    file_role: str
    file_type: str = UNKNOWN
    label: str | None = None
    publication_date: str | None = None
    publication_version: str | None = None
    supersedes: str | None = None
    correction_notice: str | None = None


@dataclass
class DiscoveredOEBDataset:
    title: str
    description: str
    source_url: str
    detail_path: str
    report_frequency: str = UNKNOWN
    access_level: str | None = None
    file_types: list[str] = field(default_factory=list)
    last_publisher_update: str | None = None
    current_files: list[DiscoveredFile] = field(default_factory=list)
    archive_files: list[DiscoveredFile] = field(default_factory=list)
    historical_start_year: str | None = None
    blank_to_zero: bool = False
    confidentiality_omission: bool = False
    identity_key: str = ""
    detail_fetched: bool = False

    def fingerprint(self) -> str:
        current = ",".join(sorted(item.url for item in self.current_files))
        archives = ",".join(sorted(item.url for item in self.archive_files))
        material = "|".join(
            [
                self.title,
                self.description,
                self.source_url,
                self.report_frequency,
                ",".join(self.file_types),
                current,
                archives,
                self.last_publisher_update or "",
                self.access_level or "",
            ]
        )
        return sha256_hex(material.encode("utf-8"))

    @property
    def current_file_url(self) -> str | None:
        return self.current_files[0].url if self.current_files else None

    @property
    def archive_count(self) -> int:
        return len(self.archive_files)


def slugify(value: str, limit: int = 120) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")
    return slug[:limit] or "unnamed"


def parse_oeb_inventory(html: str, *, base_url: str = INVENTORY_URL) -> list[DiscoveredOEBDataset]:
    soup = BeautifulSoup(html, "lxml")
    rows = soup.select(".view-open-data .views-row")
    records: list[DiscoveredOEBDataset] = []
    seen: set[str] = set()
    for row in rows:
        item = _parse_inventory_row(row, base_url)
        if item is None or item.identity_key in seen:
            continue
        seen.add(item.identity_key)
        records.append(item)
    return records


def parse_oeb_detail(html: str, item: DiscoveredOEBDataset, *, base_url: str = HOMEPAGE) -> DiscoveredOEBDataset:
    soup = BeautifulSoup(html, "lxml")
    title = _field_text(soup, "field--name-title") or item.title
    description = _labelled_body(soup) or item.description
    frequency = _field_text(soup, "field--name-field-update-frequency") or item.report_frequency
    access = _field_text(soup, "field--name-field-access-level")
    file_types = _split_types(_field_text(soup, "field--name-field-file-types"))
    last_updated = _parse_last_updated(_field_text(soup, "field--name-field-update-frequency-note"))
    current_files, archive_files = _parse_file_block(soup, base_url)
    if not file_types:
        file_types = sorted({entry.file_type for entry in current_files + archive_files if entry.file_type != UNKNOWN})
    else:
        extra = {entry.file_type for entry in current_files + archive_files if entry.file_type != UNKNOWN}
        file_types = sorted(set(file_types) | extra)
    item.title = title or item.title
    item.description = description or item.description
    item.report_frequency = _normalize_frequency(frequency)
    item.access_level = access or item.access_level
    item.file_types = file_types or item.file_types
    item.last_publisher_update = last_updated
    item.current_files = current_files
    item.archive_files = archive_files
    item.historical_start_year = _start_year(item.description)
    item.blank_to_zero = _blank_to_zero(item.description)
    item.confidentiality_omission = "omitted for reasons of confidentiality" in item.description.lower()
    item.detail_fetched = True
    return item


def infer_family(title: str) -> str:
    lower = title.lower()
    if "reporting & record keeping" in lower or "rrr" in lower:
        return "rrr"
    if "current electricity rates" in lower or "current natural gas rates" in lower:
        return "current_rates"
    if "distribution rates databases" in lower:
        return "historical_rates"
    if "service area" in lower or "mapping" in lower:
        return "gis"
    if "scorecard" in lower:
        return "scorecard"
    if "complaint" in lower:
        return "complaints"
    if "application" in lower:
        return "applications"
    return UNKNOWN


def infer_subject(family: str, title: str) -> str:
    if family == "rrr":
        section = infer_regulatory_section(title) or ""
        mapping = {
            "2.1.16": "leap",
            "2.1.19": "billing_accuracy_public_safety",
            "2.1.2": "customers_connections",
            "2.1.4.1": "service_quality",
            "2.1.4.2.10": "major_event_response",
            "2.1.4.2": "system_reliability",
            "2.1.5.1": "labour",
            "2.1.5.2": "capital",
            "2.1.5.3": "supply_and_delivery",
            "2.1.5.4": "demand_and_revenue",
            "2.1.5.5": "utility_characteristics",
            "2.1.5.6": "regulated_return",
        }
        for key, value in mapping.items():
            if section == key or section.startswith(key + "."):
                return value
        return "rrr"
    return family if family != UNKNOWN else UNKNOWN


def infer_regulatory_section(title: str) -> str | None:
    match = re.search(r"Section\s+([0-9]+(?:\.[0-9]+)*)", title, re.I)
    return match.group(1) if match else None


def infer_energy_type(title: str, description: str) -> str:
    blob = f"{title} {description}".lower()
    gas = "natural gas" in blob
    elec = "electricity" in blob or "distributor" in blob or "rrr" in blob
    if gas and elec:
        return "electricity_and_natural_gas"
    if gas:
        return "natural_gas"
    if elec:
        return "electricity"
    return UNKNOWN


def infer_entity_type(title: str, description: str) -> str:
    blob = f"{title} {description}".lower()
    if "electricity transmitter" in blob:
        return "electricity_transmitter"
    if "natural gas distributor" in blob and "electricity distributor" in blob:
        return "electricity_and_natural_gas_distributor"
    if "natural gas" in blob and "electricity" not in blob:
        return "natural_gas_distributor"
    if "electricity distributor" in blob or "rrr" in blob:
        return "electricity_distributor"
    return UNKNOWN


def _parse_inventory_row(row: Tag, base_url: str) -> DiscoveredOEBDataset | None:
    link = row.select_one(".views-field-title a")
    if link is None:
        return None
    title = _norm(link.get_text(" ", strip=True))
    href = (link.get("href") or "").strip()
    if not title or not href:
        return None
    source_url = urljoin(base_url, href)
    path = href.rstrip("/").split("/")[-1]
    body = row.select_one(".views-field-body")
    description = _norm(body.get_text(" ", strip=True)) if body else ""
    freq_el = row.select_one(".views-field-field-update-frequency .field-content")
    frequency = _normalize_frequency(freq_el.get_text(" ", strip=True) if freq_el else "")
    return DiscoveredOEBDataset(
        title=title,
        description=description,
        source_url=source_url,
        detail_path=path,
        report_frequency=frequency,
        historical_start_year=_start_year(description),
        blank_to_zero=_blank_to_zero(description),
        confidentiality_omission="omitted for reasons of confidentiality" in description.lower(),
        identity_key=f"oeb:opendata:{path}",
    )


def _parse_file_block(soup: BeautifulSoup, base_url: str) -> tuple[list[DiscoveredFile], list[DiscoveredFile]]:
    block = soup.select_one(".field--name-field-wysiwyg-url .field__item")
    if block is None:
        return [], []
    current: list[DiscoveredFile] = []
    archives: list[DiscoveredFile] = []
    archive_started = False
    previous_current: str | None = None
    for child in block.children:
        if not isinstance(child, Tag):
            continue
        text = child.get_text(" ", strip=True).lower()
        if child.name in {"p", "div"} and text.startswith("archive"):
            archive_started = True
            continue
        if child.name == "details":
            archives.extend(_archive_from_details(child, base_url, previous_current))
            archive_started = True
            continue
        for anchor in child.find_all("a", href=True) if child.name != "a" else [child]:
            href = urljoin(base_url, anchor["href"])
            if not _looks_like_file(href):
                continue
            entry = DiscoveredFile(
                url=href,
                file_role="ARCHIVE" if archive_started else "CURRENT",
                file_type=_file_type(href),
                publication_version=_version_from_url(href),
            )
            if archive_started:
                archives.append(entry)
            else:
                current.append(entry)
                previous_current = href
    if current and archives:
        for item in archives:
            if item.supersedes is None:
                item.supersedes = current[0].url
            if "2024-2" in current[0].url or "correction" in (item.correction_notice or "").lower():
                current[0].correction_notice = current[0].correction_notice or (
                    "OEB may republish corrected historical RRR files; later current URL is not the same artifact."
                )
    return current, archives


def _archive_from_details(details: Tag, base_url: str, supersedes: str | None) -> list[DiscoveredFile]:
    summary = details.find("summary")
    label = _norm(summary.get_text(" ", strip=True)) if summary else None
    published = None
    if label:
        match = re.search(r"published\s+(.+)$", label, re.I)
        published = match.group(1).strip() if match else None
    files = []
    for anchor in details.find_all("a", href=True):
        href = urljoin(base_url, anchor["href"])
        if not _looks_like_file(href):
            continue
        files.append(
            DiscoveredFile(
                url=href,
                file_role="ARCHIVE",
                file_type=_file_type(href),
                label=label,
                publication_date=published,
                publication_version=_version_from_url(href),
                supersedes=supersedes,
            )
        )
    return files


def _labelled_body(soup: BeautifulSoup) -> str:
    for body in soup.select(".field--name-body"):
        label = body.select_one(".field__label")
        if label and "description" in label.get_text(" ", strip=True).lower():
            item = body.select_one(".field__item")
            return _norm(item.get_text(" ", strip=True) if item else body.get_text(" ", strip=True))
    return ""


def _field_text(soup: BeautifulSoup, class_name: str) -> str:
    el = soup.select_one(f".{class_name}")
    if el is None:
        return ""
    item = el.select_one(".field__item") or el.select_one(".field-content") or el
    label = el.select_one(".field__label")
    text = _norm(item.get_text(" ", strip=True))
    if label:
        label_text = _norm(label.get_text(" ", strip=True)).rstrip(":")
        if text.lower().startswith(label_text.lower()):
            text = text[len(label_text) :].lstrip(" :")
    return text


def _parse_last_updated(text: str) -> str | None:
    if not text:
        return None
    match = re.search(r"last updated:\s*(.+)$", text, re.I)
    return match.group(1).strip() if match else text.strip() or None


def _normalize_frequency(value: str) -> str:
    text = _norm(value).lower()
    if not text:
        return UNKNOWN
    mapping = {
        "daily": "daily",
        "monthly": "monthly",
        "quarterly": "quarterly",
        "annually": "annually",
        "annual": "annually",
        "as needed": "as_needed",
        "as-needed": "as_needed",
    }
    return mapping.get(text, UNKNOWN if text in {"n/a", "not specified"} else text.replace(" ", "_"))


def _split_types(text: str) -> list[str]:
    if not text:
        return []
    parts = re.split(r"[,/;]| and ", text)
    return [part.strip().lower() for part in parts if part.strip()]


def _file_type(url: str) -> str:
    lower = url.split("?")[0].lower()
    for ext, name in _FILE_EXT.items():
        if lower.endswith(ext):
            return name
    return UNKNOWN


def _looks_like_file(url: str) -> bool:
    lower = url.split("?")[0].lower()
    return any(lower.endswith(ext) for ext in _FILE_EXT) or "/documents/opendata/" in lower or "/_html/xml/" in lower


def _version_from_url(url: str) -> str | None:
    match = re.search(r"/rrr/([^/]+)/", url)
    if match:
        return match.group(1)
    match = re.search(r"(20\d{2}(?:-\d+)?)", url)
    return match.group(1) if match else None


def _start_year(description: str) -> str | None:
    match = re.search(r"start year[^\d]{0,40}(20\d{2})", description, re.I)
    if match:
        return match.group(1)
    match = re.search(r"beginning in\s+(20\d{2})", description, re.I)
    return match.group(1) if match else None


def _blank_to_zero(description: str) -> bool:
    return "populated with zero" in description.lower()


def _norm(value: str) -> str:
    text = unescape(value or "")
    text = text.replace("\xa0", " ").replace("\u2011", "-").replace("\u2013", "-")
    return re.sub(r"\s+", " ", text).strip()
