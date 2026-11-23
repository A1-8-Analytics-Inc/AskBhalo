from __future__ import annotations

import re
from datetime import datetime, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from data_platform.config import Settings, get_settings
from data_platform.exceptions import SourceUnavailableError
from data_platform.hashing import sha256_hex
from data_platform.ingestion.sources.ieso.catalog_parser import (
    DIRECTORY_URL,
    UNKNOWN,
    DiscoveredDataset,
    parse_ieso_directory,
    slugify,
)
from data_platform.logging import get_logger
from data_platform.models.semantic import CatalogChange, CatalogScan, DatasetCategoryMap, DatasetFormat
from data_platform.models.source import Publisher, SourceCategory, SourceDataset

logger = get_logger("ieso.catalog")


class IESOCatalogDiscoveryAdapter:
    """Discovers IESO Data Directory reports. Does not ingest payloads."""

    def __init__(self, settings: Settings | None = None, client: httpx.Client | None = None):
        self.settings = settings or get_settings()
        self._client = client

    def fetch_directory(self, *, html: str | None = None, url: str = DIRECTORY_URL) -> tuple[str, str]:
        if html is not None:
            return html, sha256_hex(html.encode("utf-8"))
        try:
            client = self._client or httpx.Client(
                timeout=self.settings.http_timeout_seconds,
                headers={"User-Agent": self.settings.http_user_agent},
                follow_redirects=True,
            )
            close = self._client is None
            try:
                response = client.get(url)
            finally:
                if close:
                    client.close()
        except httpx.HTTPError as exc:
            raise SourceUnavailableError(f"IESO Data Directory unavailable: {exc}") from exc
        if response.status_code >= 400:
            raise SourceUnavailableError(f"IESO Data Directory HTTP {response.status_code}")
        payload = response.text
        return payload, sha256_hex(payload.encode("utf-8"))

    def discover(self, html: str) -> list[DiscoveredDataset]:
        return parse_ieso_directory(html)


def persist_catalog(
    session: Session,
    datasets: list[DiscoveredDataset],
    *,
    content_hash: str,
    source_url: str = DIRECTORY_URL,
) -> CatalogScan:
    now = datetime.now(timezone.utc)
    publisher = session.scalar(select(Publisher).where(Publisher.slug == "ieso"))
    if publisher is None:
        raise RuntimeError("IESO publisher is not seeded. Run `python -m data_platform.cli seed`.")

    scan = CatalogScan(
        publisher_id=publisher.id,
        started_at=now,
        status="started",
        source_url=source_url,
        content_hash=content_hash,
    )
    session.add(scan)
    session.flush()

    categories = _ensure_categories(session, publisher.id)
    previous = {
        row.identity_key: row
        for row in session.scalars(select(SourceDataset).where(SourceDataset.publisher_id == publisher.id))
        if row.identity_key
    }
    existing_by_slug = {
        row.slug: row
        for row in session.scalars(select(SourceDataset).where(SourceDataset.publisher_id == publisher.id))
    }

    seen_keys: set[str] = set()
    new_count = 0
    changed_count = 0
    parent_links: list[tuple[SourceDataset, str]] = []

    for item in datasets:
        seen_keys.add(item.identity_key)
        category = categories[slugify(item.category)]
        record = previous.get(item.identity_key)
        if record is None and item.identity_key == "ieso:dir:Demand":
            record = existing_by_slug.get("hourly_ontario_market_demand")
        if record is None:
            record = SourceDataset(
                publisher_id=publisher.id,
                slug=_unique_slug(existing_by_slug, item),
                name=item.title,
                description=item.description,
                domain="energy",
                topic=slugify(item.category),
                jurisdiction="ontario",
                geographic_coverage=UNKNOWN,
                source_url=item.source_url,
                access_method="http_get",
                source_format=item.formats[0] if item.formats else UNKNOWN,
                expected_frequency=item.report_frequency,
                historical_start=_range_start(item.report_range),
                historical_end=_range_end(item.report_range),
                licence_name="IESO public data",
                licence_url=DIRECTORY_URL,
                authoritative_status="authoritative",
                ingestion_priority=100,
                active=item.source_status != "archived",
            )
            session.add(record)
            session.flush()
            existing_by_slug[record.slug] = record
            _change(session, scan.id, record.id, "NEW_DATASET", None, None, item.title, now)
            new_count += 1
        else:
            diffs = _diff(record, item)
            for change_type, field_name, old, new in diffs:
                _change(session, scan.id, record.id, change_type, field_name, old, new, now)
                changed_count += 1
            if diffs:
                record.last_catalog_change_at = now

        _apply_catalog_fields(record, item, category.id, now)
        previous[item.identity_key] = record
        _replace_formats(session, record.id, item)
        _ensure_category_map(session, record.id, category.id)
        if item.related_parent_identity:
            parent_links.append((record, item.related_parent_identity))

    for record, parent_key in parent_links:
        parent = previous.get(parent_key)
        if parent is not None and parent.id != record.id:
            record.parent_dataset_id = parent.id

    removed_count = 0
    for key, record in previous.items():
        if key in seen_keys:
            continue
        _change(
            session,
            scan.id,
            record.id,
            "REMOVED_DATASET",
            "source_status",
            record.source_status,
            "removed_from_directory",
            now,
        )
        if record.source_status == "current":
            record.source_status = "removed_from_directory"
        record.last_catalog_change_at = now
        removed_count += 1

    scan.completed_at = datetime.now(timezone.utc)
    scan.status = "succeeded"
    scan.datasets_seen = len(datasets)
    scan.new_count = new_count
    scan.changed_count = changed_count
    scan.removed_count = removed_count
    logger.info(
        "catalog_scan_complete",
        seen=scan.datasets_seen,
        new=new_count,
        changed=changed_count,
        removed=removed_count,
    )
    return scan


def _ensure_categories(session: Session, publisher_id) -> dict[str, SourceCategory]:
    found = {}
    for name, order in [
        ("Featured Reports", 5),
        ("Demand", 10),
        ("Supply", 20),
        ("Price", 30),
        ("System Adequacy", 40),
        ("Operating Reserve", 50),
        ("Transmission", 60),
        ("Archive", 90),
    ]:
        slug = slugify(name)
        row = session.scalar(
            select(SourceCategory).where(SourceCategory.publisher_id == publisher_id, SourceCategory.slug == slug)
        )
        if row is None:
            row = SourceCategory(
                publisher_id=publisher_id,
                slug=slug,
                name=name,
                kind="presentation" if slug == "featured_reports" else "subject",
                sort_order=order,
                active=True,
            )
            session.add(row)
            session.flush()
        found[slug] = row
    return found


def _unique_slug(existing: dict[str, SourceDataset], item: DiscoveredDataset) -> str:
    base = slugify(item.title)
    if base not in existing:
        return base
    candidate = f"{base}_{slugify(item.category)}"
    suffix = 2
    while candidate in existing:
        candidate = f"{base}_{suffix}"
        suffix += 1
    return candidate[:120]


def _apply_catalog_fields(record: SourceDataset, item: DiscoveredDataset, category_id, now) -> None:
    record.canonical_source_name = item.title
    record.name = item.title
    if record.slug != "hourly_ontario_market_demand":
        record.description = item.description
    record.source_url = item.source_url
    record.report_description_url = item.report_description_url
    record.public_report_base_url = item.public_report_base_url
    record.source_status = item.source_status
    record.report_frequency = item.report_frequency
    record.source_format = item.formats[0] if item.formats else record.source_format
    record.expected_frequency = item.report_frequency
    record.historical_start = _range_start(item.report_range) or record.historical_start
    record.historical_end = _range_end(item.report_range)
    record.historical_data_available = item.historical_data_available
    record.catalog_fingerprint = item.fingerprint()
    record.identity_key = item.identity_key
    record.source_category_id = category_id
    record.is_featured = item.is_featured
    record.topic = slugify(item.category)
    if record.catalog_first_seen_at is None:
        record.catalog_first_seen_at = now
    record.catalog_last_seen_at = now
    if record.productization_status in {None, "discovered", "catalogued"} and record.slug == "hourly_ontario_market_demand":
        record.productization_status = "productized"
    elif record.productization_status in {None, "discovered"}:
        record.productization_status = "catalogued"


def _diff(record: SourceDataset, item: DiscoveredDataset) -> list[tuple[str, str, str | None, str | None]]:
    diffs: list[tuple[str, str, str | None, str | None]] = []
    if not record.catalog_fingerprint:
        return diffs
    if record.name and record.name != item.title:
        diffs.append(("RENAMED_DATASET", "name", record.name, item.title))
    if record.description and item.description not in {UNKNOWN, record.description} and record.description != item.description:
        diffs.append(("DESCRIPTION_CHANGED", "description", record.description[:200], item.description[:200]))
    if (record.public_report_base_url or "") != (item.public_report_base_url or ""):
        diffs.append(
            ("SOURCE_URL_CHANGED", "public_report_base_url", record.public_report_base_url, item.public_report_base_url)
        )
    if record.catalog_fingerprint != item.fingerprint():
        if record.source_format and item.formats and record.source_format not in item.formats:
            diffs.append(("FORMAT_CHANGED", "formats", record.source_format, ",".join(item.formats)))
        if record.historical_start and item.report_range and record.historical_start not in item.report_range:
            diffs.append(
                ("REPORT_RANGE_CHANGED", "report_range", record.historical_start, item.report_range)
            )
        if record.topic and record.topic != slugify(item.category):
            diffs.append(("CATEGORY_CHANGED", "category", record.topic, slugify(item.category)))
        if record.source_status == "archived" and item.source_status == "current":
            diffs.append(("REACTIVATED", "source_status", record.source_status, item.source_status))
        elif record.source_status == "current" and item.source_status == "archived":
            diffs.append(("ARCHIVED", "source_status", record.source_status, item.source_status))
        if not diffs:
            diffs.append(("UNKNOWN_CHANGE", "fingerprint", record.catalog_fingerprint, item.fingerprint()))
    return diffs


def _replace_formats(session: Session, dataset_id, item: DiscoveredDataset) -> None:
    existing = session.scalars(select(DatasetFormat).where(DatasetFormat.source_dataset_id == dataset_id)).all()
    have = {row.format_name: row for row in existing}
    for fmt in dict.fromkeys(item.formats):
        if fmt not in have:
            session.add(
                DatasetFormat(
                    source_dataset_id=dataset_id,
                    format_name=fmt,
                    current_url=item.format_urls.get(fmt),
                )
            )
        else:
            have[fmt].current_url = item.format_urls.get(fmt)


def _ensure_category_map(session: Session, dataset_id, category_id) -> None:
    exists = session.scalar(
        select(DatasetCategoryMap).where(
            DatasetCategoryMap.source_dataset_id == dataset_id,
            DatasetCategoryMap.category_id == category_id,
        )
    )
    if exists is None:
        session.add(DatasetCategoryMap(source_dataset_id=dataset_id, category_id=category_id, is_primary=True))


def _change(session, scan_id, dataset_id, change_type, field_name, old, new, now) -> None:
    session.add(
        CatalogChange(
            catalog_scan_id=scan_id,
            source_dataset_id=dataset_id,
            change_type=change_type,
            field_name=field_name,
            old_value=old,
            new_value=new,
            created_at=now,
        )
    )


def _range_start(text: str | None) -> str | None:
    if not text or text == UNKNOWN:
        return None
    match = re.search(r"(19|20)\d{2}", text)
    return match.group(0) if match else None


def _range_end(text: str | None) -> str | None:
    if not text:
        return None
    if "present" in text.lower():
        return None
    years = re.findall(r"((?:19|20)\d{2})", text)
    if len(years) >= 2:
        return years[-1]
    return None
