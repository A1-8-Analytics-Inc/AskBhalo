from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup, Tag

from data_platform.hashing import sha256_hex

DIRECTORY_URL = "https://www.ieso.ca/en/Power-Data/Data-Directory"
CANONICAL_CATEGORIES = (
    "Demand",
    "Supply",
    "Price",
    "System Adequacy",
    "Operating Reserve",
    "Transmission",
    "Archive",
)
FEATURED_CATEGORY = "Featured Reports"
UNKNOWN = "unknown"


@dataclass
class DiscoveredDataset:
    title: str
    category: str
    description: str
    source_url: str
    report_description_url: str | None
    public_report_base_url: str | None
    formats: list[str] = field(default_factory=list)
    format_urls: dict[str, str] = field(default_factory=dict)
    report_range: str | None = None
    report_frequency: str = UNKNOWN
    source_status: str = "current"
    historical_data_available: bool | None = None
    historical_notes: str | None = None
    related_parent_identity: str | None = None
    identity_key: str = ""
    is_featured: bool = False
    extra_links: list[str] = field(default_factory=list)

    def fingerprint(self) -> str:
        material = "|".join(
            [
                self.title,
                self.category,
                self.description,
                self.source_url or "",
                self.public_report_base_url or "",
                ",".join(sorted(self.formats)),
                self.report_range or "",
                self.source_status,
            ]
        )
        return sha256_hex(material.encode("utf-8"))


def slugify(value: str, limit: int = 120) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")
    return slug[:limit] or "unnamed"


def parse_ieso_directory(html: str, *, base_url: str = DIRECTORY_URL) -> list[DiscoveredDataset]:
    soup = BeautifulSoup(html, "lxml")
    featured_titles: set[str] = set()
    records: list[DiscoveredDataset] = []

    for pane in soup.select("div.tab-pane"):
        heading = pane.find("h2")
        if heading is None:
            continue
        category = heading.get_text(" ", strip=True)
        if category == FEATURED_CATEGORY:
            for head in pane.select(".ieso-expand-head"):
                featured_titles.add(_norm(head.get_text(" ", strip=True)))
            continue
        if category not in CANONICAL_CATEGORIES:
            continue
        for block in pane.select(".ieso-expand"):
            primary = _parse_expand_block(block, category, base_url)
            if primary is None:
                continue
            records.append(primary)
            records.extend(_parse_related_historical(block, primary, category, base_url))

    by_key: dict[str, DiscoveredDataset] = {}
    for record in records:
        record.is_featured = _norm(record.title) in featured_titles or any(
            _norm(record.title).startswith(_norm(title)) or _norm(title).startswith(_norm(record.title))
            for title in featured_titles
        )
        existing = by_key.get(record.identity_key)
        if existing is None:
            by_key[record.identity_key] = record
            continue
        if record.category not in {existing.category}:
            existing.extra_links.append(f"also_listed:{record.category}")
        if record.is_featured:
            existing.is_featured = True
        if len(record.description) > len(existing.description):
            existing.description = record.description
        for fmt, url in record.format_urls.items():
            existing.format_urls.setdefault(fmt, url)
            if fmt not in existing.formats:
                existing.formats.append(fmt)
    return list(by_key.values())


def _parse_expand_block(block: Tag, category: str, base_url: str) -> DiscoveredDataset | None:
    head = block.select_one(".ieso-expand-head")
    body = block.select_one(".ieso-expand-body")
    if head is None or body is None:
        return None
    title = head.get_text(" ", strip=True)
    if not title:
        return None
    description = _primary_description(body)
    formats, format_urls, range_text, range_url = _extract_formats_and_range(body, base_url)
    desc_url = _description_url(body, base_url)
    public_base = _directory_url(format_urls, range_url)
    identity = _identity_key(public_base, format_urls, title, category)
    historical = bool(re.search(r"related historical|historical reports", body.get_text(" ", strip=True), re.I))
    source_status = "archived" if category == "Archive" else "current"
    return DiscoveredDataset(
        title=title,
        category=category,
        description=description or UNKNOWN,
        source_url=public_base or desc_url or base_url,
        report_description_url=desc_url,
        public_report_base_url=public_base,
        formats=formats,
        format_urls=format_urls,
        report_range=range_text,
        report_frequency=_infer_frequency(range_text),
        source_status=source_status,
        historical_data_available=historical if historical else None,
        identity_key=identity,
    )


def _parse_related_historical(
    block: Tag, parent: DiscoveredDataset, category: str, base_url: str
) -> list[DiscoveredDataset]:
    body = block.select_one(".ieso-expand-body")
    if body is None:
        return []
    text = body.get_text("\n", strip=True)
    if "RELATED HISTORICAL" not in text.upper() and "HISTORICAL REPORTS" not in text.upper():
        return []
    found: list[DiscoveredDataset] = []
    for anchor in body.find_all("a"):
        href = anchor.get("href") or ""
        label = anchor.get_text(" ", strip=True)
        abs_url = urljoin(base_url, href)
        if "Hourly Ontario and Market Demands, 1994-2002" in (anchor.parent.get_text(" ", strip=True) if anchor.parent else ""):
            label = "Hourly Ontario and Market Demands, 1994-2002"
        if "Demand/PUB_Demand.csv" in href or href.rstrip("/").endswith("/Demand"):
            found.append(
                DiscoveredDataset(
                    title="Hourly Ontario and Market Demand (2002–present)",
                    category=category,
                    description="Ontario demand and Market demand for each hour of the day. Report range 2002–present.",
                    source_url=abs_url,
                    report_description_url=parent.report_description_url,
                    public_report_base_url="https://reports-public.ieso.ca/public/Demand/",
                    formats=["csv"],
                    format_urls={"csv": "https://reports-public.ieso.ca/public/Demand/PUB_Demand.csv"},
                    report_range="2002-present",
                    report_frequency="daily",
                    source_status="historical",
                    historical_data_available=True,
                    related_parent_identity=parent.identity_key,
                    identity_key="ieso:dir:Demand",
                )
            )
        elif "HourlyDemands_1994-2002" in href or "1994-2002" in label:
            found.append(
                DiscoveredDataset(
                    title="Hourly Ontario and Market Demands, 1994-2002",
                    category=category,
                    description=(
                        "Ontario demand and market demand for each hour of the day since January 1, 1994 "
                        "to April 30, 2002. Values for December 2001 are not available."
                    ),
                    source_url=abs_url,
                    report_description_url=None,
                    public_report_base_url=abs_url,
                    formats=["csv"],
                    format_urls={"csv": abs_url},
                    report_range="1994-04-2002",
                    report_frequency=UNKNOWN,
                    source_status="archived",
                    historical_data_available=True,
                    related_parent_identity=parent.identity_key,
                    identity_key="ieso:media:HourlyDemands_1994-2002",
                )
            )
    # Deduplicate related
    unique: dict[str, DiscoveredDataset] = {}
    for item in found:
        unique[item.identity_key] = item
    return list(unique.values())


def _primary_description(body: Tag) -> str:
    for paragraph in body.find_all("p"):
        text = paragraph.get_text(" ", strip=True)
        if not text or text.lower().startswith("most recent") or text.lower().startswith("report range"):
            continue
        if "related historical" in text.lower():
            continue
        cleaned = re.sub(r"\s+", " ", text)
        cleaned = re.sub(r"See the full report description\.?", "", cleaned, flags=re.I).strip()
        if cleaned:
            return cleaned
    return UNKNOWN


def _extract_formats_and_range(body: Tag, base_url: str) -> tuple[list[str], dict[str, str], str | None, str | None]:
    formats: list[str] = []
    format_urls: dict[str, str] = {}
    range_text = None
    range_url = None
    blob = body.get_text(" ", strip=True)
    range_match = re.search(r"Report Range:\s*(.+?)(?:Most Recent|$)", blob, flags=re.I)
    if range_match:
        range_text = range_match.group(1).strip()
        range_text = re.split(r"RELATED|HISTORICAL|This report", range_text, maxsplit=1)[0].strip()
    for anchor in body.find_all("a"):
        href = urljoin(base_url, anchor.get("href") or "")
        label = anchor.get_text(" ", strip=True).lower()
        if label in {"xml", "csv", "html", "xlsx"}:
            formats.append(label)
            format_urls[label] = href
        if anchor.find_previous(string=re.compile(r"Report Range", re.I)) and range_url is None:
            if "reports-public.ieso.ca" in href:
                range_url = href
    if not formats:
        for token in ("xml", "csv", "html", "xlsx"):
            if re.search(rf"\b{token}\b", blob, re.I):
                formats.append(token)
    unique_formats = list(dict.fromkeys(formats))
    return unique_formats, format_urls, range_text, range_url


def _description_url(body: Tag, base_url: str) -> str | None:
    for anchor in body.find_all("a"):
        text = anchor.get_text(" ", strip=True).lower()
        href = urljoin(base_url, anchor.get("href") or "")
        if "full report description" in text or "report description" in text or href.endswith(".pdf"):
            if "help" in href.lower() or href.endswith(".pdf"):
                return href
    return None


def _directory_url(format_urls: dict[str, str], range_url: str | None) -> str | None:
    if range_url and range_url.endswith("/"):
        return range_url
    for url in format_urls.values():
        parsed = urlparse(url)
        if "reports-public.ieso.ca" in parsed.netloc and "/public/" in parsed.path:
            parts = parsed.path.rstrip("/").split("/")
            if parts[-1].startswith("PUB_"):
                return f"{parsed.scheme}://{parsed.netloc}{'/'.join(parts[:-1])}/"
            return f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
    return range_url


def _identity_key(public_base: str | None, format_urls: dict[str, str], title: str, category: str) -> str:
    url = public_base or next(iter(format_urls.values()), None)
    if url:
        parsed = urlparse(url)
        path = parsed.path.rstrip("/")
        if "/public/" in path:
            marker = path.split("/public/", 1)[-1]
            return f"ieso:dir:{marker.split('/PUB_')[0].strip('/')}"
        if parsed.path:
            return f"ieso:url:{path.strip('/')}"
    return f"ieso:title:{slugify(category)}:{slugify(title)}"


def _infer_frequency(range_text: str | None) -> str:
    if not range_text:
        return UNKNOWN
    text = range_text.lower()
    if "daily" in text:
        return "daily"
    if "monthly" in text:
        return "monthly"
    if "annual" in text or "yearly" in text:
        return "annual"
    return UNKNOWN


def _norm(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()
