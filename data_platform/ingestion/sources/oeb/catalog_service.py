from __future__ import annotations

from datetime import datetime, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from data_platform.config import Settings, get_settings
from data_platform.exceptions import SourceUnavailableError
from data_platform.hashing import sha256_hex
from data_platform.ingestion.sources.oeb.catalog_parser import (
    INVENTORY_URL,
    LICENCE_NAME,
    LICENCE_URL,
    UNKNOWN,
    DiscoveredOEBDataset,
    infer_energy_type,
    infer_entity_type,
    infer_family,
    infer_regulatory_section,
    infer_subject,
    parse_oeb_detail,
    parse_oeb_inventory,
    slugify,
)
from data_platform.logging import get_logger
from data_platform.models.organization import DatasetFile
from data_platform.models.semantic import CatalogChange, CatalogScan, DatasetCategoryMap, DatasetFormat, SourcePrioritization
from data_platform.models.source import Publisher, SourceCategory, SourceDataset

logger = get_logger("oeb.catalog")

PRIORITY_IDENTITY_HINTS = (
    "section-212-market-monitoring",
    "section-2154-demand-and-revenue",
    "section-2155-utility",
    "section-2142-system-reliability",
    "section-2141-reporting-service",
    "service-areas-mapping-data",
)


class OEBCatalogDiscoveryAdapter:
    """Discovers the OEB Open Data inventory. Does not ingest payloads."""

    def __init__(self, settings: Settings | None = None, client: httpx.Client | None = None):
        self.settings = settings or get_settings()
        self._client = client

    def fetch_html(self, *, html: str | None = None, url: str = INVENTORY_URL) -> tuple[str, str]:
        if html is not None:
            return html, sha256_hex(html.encode("utf-8"))
        payload = self._get(url)
        return payload, sha256_hex(payload.encode("utf-8"))

    def discover_inventory(self, html: str) -> list[DiscoveredOEBDataset]:
        return parse_oeb_inventory(html)

    def enrich(
        self,
        datasets: list[DiscoveredOEBDataset],
        *,
        detail_html: dict[str, str] | None = None,
        fetch_details: bool = True,
    ) -> list[DiscoveredOEBDataset]:
        out = []
        for item in datasets:
            html = None
            if detail_html is not None:
                html = detail_html.get(item.detail_path) or detail_html.get(item.source_url)
            elif fetch_details:
                html = self._get(item.source_url)
            if html:
                item = parse_oeb_detail(html, item)
            out.append(item)
        return out

    def _get(self, url: str) -> str:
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
            raise SourceUnavailableError(f"OEB Open Data unavailable: {exc}") from exc
        if response.status_code >= 400:
            raise SourceUnavailableError(f"OEB Open Data HTTP {response.status_code} for {url}")
        return response.text


def persist_oeb_catalog(
    session: Session,
    datasets: list[DiscoveredOEBDataset],
    *,
    content_hash: str,
    source_url: str = INVENTORY_URL,
) -> CatalogScan:
    now = datetime.now(timezone.utc)
    publisher = session.scalar(select(Publisher).where(Publisher.slug == "oeb"))
    if publisher is None:
        raise RuntimeError("OEB publisher is not seeded. Run `python -m data_platform.cli seed`.")

    scan = CatalogScan(
        publisher_id=publisher.id,
        started_at=now,
        status="started",
        source_url=source_url,
        content_hash=content_hash,
    )
    session.add(scan)
    session.flush()

    categories = _ensure_categories(session, publisher.id, datasets)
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

    for item in datasets:
        seen_keys.add(item.identity_key)
        family = infer_family(item.title)
        subject = infer_subject(family, item.title)
        category = categories.get(subject) or categories.get(family) or categories["other"]
        record = previous.get(item.identity_key)
        if record is None:
            record = SourceDataset(
                publisher_id=publisher.id,
                slug=_unique_slug(existing_by_slug, item),
                name=item.title,
                description=item.description or item.title,
                domain="energy",
                topic=subject,
                jurisdiction="ontario",
                geographic_coverage="Ontario",
                source_url=item.source_url,
                access_method="http_get",
                source_format=item.file_types[0] if item.file_types else UNKNOWN,
                expected_frequency=item.report_frequency,
                historical_start=item.historical_start_year,
                historical_end=None,
                licence_name=LICENCE_NAME,
                licence_url=LICENCE_URL,
                authoritative_status="authoritative",
                ingestion_priority=_ingestion_priority(item),
                active=True,
            )
            session.add(record)
            session.flush()
            existing_by_slug[record.slug] = record
            _change(session, scan.id, record.id, "NEW_DATASET", None, None, item.title, now)
            new_count += 1
        else:
            diffs = diff_oeb_catalog(record, item)
            for change_type, field_name, old, new in diffs:
                _change(session, scan.id, record.id, change_type, field_name, old, new, now)
                changed_count += 1
            if diffs:
                record.last_catalog_change_at = now
                record.catalog_change_status = diffs[0][0]
            else:
                record.catalog_change_status = "UNCHANGED"

        _apply_catalog_fields(record, item, category.id, family, subject, now)
        previous[item.identity_key] = record
        _replace_formats(session, record.id, item)
        _replace_files(session, record.id, item, now)
        _ensure_category_map(session, record.id, category.id)
        _upsert_prioritization(session, record, item)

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
        record.catalog_change_status = "REMOVED_DATASET"
        record.last_catalog_change_at = now
        removed_count += 1

    scan.completed_at = datetime.now(timezone.utc)
    scan.status = "succeeded"
    scan.datasets_seen = len(datasets)
    scan.new_count = new_count
    scan.changed_count = changed_count
    scan.removed_count = removed_count
    logger.info(
        "oeb_catalog_scan_complete",
        seen=scan.datasets_seen,
        new=new_count,
        changed=changed_count,
        removed=removed_count,
    )
    return scan


def diff_oeb_catalog(record: SourceDataset, item: DiscoveredOEBDataset) -> list[tuple[str, str, str | None, str | None]]:
    diffs: list[tuple[str, str, str | None, str | None]] = []
    if record.name and record.name != item.title:
        diffs.append(("RENAMED_DATASET", "name", record.name, item.title))
    if record.description and item.description and record.description != item.description:
        diffs.append(("DESCRIPTION_CHANGED", "description", record.description[:240], item.description[:240]))
    if record.report_frequency and item.report_frequency not in {UNKNOWN, record.report_frequency}:
        if record.report_frequency != item.report_frequency:
            diffs.append(("FREQUENCY_CHANGED", "report_frequency", record.report_frequency, item.report_frequency))
    current_url = item.current_file_url or ""
    if (record.current_file_url or "") and current_url and record.current_file_url != current_url:
        diffs.append(("FILE_CHANGED", "current_file_url", record.current_file_url, current_url))
    prior_count = record.archive_count
    if prior_count is not None and item.detail_fetched:
        if item.archive_count > prior_count:
            diffs.append(("ARCHIVE_ADDED", "archive_count", str(prior_count), str(item.archive_count)))
        elif item.archive_count < prior_count:
            diffs.append(("ARCHIVE_REMOVED", "archive_count", str(prior_count), str(item.archive_count)))
    new_format = item.file_types[0] if item.file_types else None
    if record.source_format and new_format and record.source_format not in {UNKNOWN, new_format} and new_format not in (record.source_format or ""):
        if record.source_format != new_format:
            diffs.append(("FORMAT_CHANGED", "source_format", record.source_format, new_format))
    if record.source_status == "current" and item.detail_fetched is False:
        pass
    if record.catalog_fingerprint and record.catalog_fingerprint != item.fingerprint():
        if record.last_publisher_update and item.last_publisher_update and record.last_publisher_update != item.last_publisher_update:
            diffs.append(("UPDATED", "last_publisher_update", record.last_publisher_update, item.last_publisher_update))
        if not diffs:
            diffs.append(("UNKNOWN_CHANGE", "fingerprint", record.catalog_fingerprint, item.fingerprint()))
    if record.productization_status == "deprecated":
        diffs.append(("DEPRECATED", "productization_status", record.productization_status, record.productization_status))
    return diffs


def _apply_catalog_fields(
    record: SourceDataset,
    item: DiscoveredOEBDataset,
    category_id,
    family: str,
    subject: str,
    now,
) -> None:
    record.canonical_source_name = item.title
    record.name = item.title
    record.description = item.description or record.description
    record.source_url = item.source_url
    record.report_description_url = item.source_url
    record.public_report_base_url = item.current_file_url
    record.source_status = "current"
    record.report_frequency = item.report_frequency
    record.expected_frequency = item.report_frequency
    if item.file_types:
        record.source_format = item.file_types[0]
    record.historical_start = item.historical_start_year or record.historical_start
    record.historical_start_year = item.historical_start_year
    record.historical_data_available = True if item.archive_files or item.historical_start_year else record.historical_data_available
    record.catalog_fingerprint = item.fingerprint()
    record.identity_key = item.identity_key
    record.source_category_id = category_id
    record.topic = subject
    record.dataset_family = family
    record.regulatory_section = infer_regulatory_section(item.title)
    record.energy_type = infer_energy_type(item.title, item.description)
    record.regulated_entity_type = infer_entity_type(item.title, item.description)
    record.subject_area = subject
    record.current_file_url = item.current_file_url
    record.archive_available = bool(item.archive_files) if item.detail_fetched else record.archive_available
    record.archive_count = item.archive_count if item.detail_fetched else record.archive_count
    record.last_publisher_update = item.last_publisher_update
    record.access_level = item.access_level
    record.licence = LICENCE_NAME
    record.licence_name = LICENCE_NAME
    record.licence_url = LICENCE_URL
    record.publication_version = item.current_files[0].publication_version if item.current_files else None
    record.correction_notice = item.current_files[0].correction_notice if item.current_files else None
    if item.confidentiality_omission:
        note = "OEB omitted detailed rate classes for confidentiality."
        record.notes = note if not record.notes else record.notes
    if record.catalog_first_seen_at is None:
        record.catalog_first_seen_at = now
    record.catalog_last_seen_at = now
    record.first_seen_at = record.first_seen_at or now
    record.last_seen_at = now
    if record.productization_status in {None, "discovered"}:
        record.productization_status = "catalogued"
    if _is_priority(item) and record.profiling_status == "not_profiled":
        record.ingestion_priority = min(record.ingestion_priority, 20)
        record.commercial_relevance = "high"
    elif record.commercial_relevance is None:
        record.commercial_relevance = "unknown"


def _ingestion_priority(item: DiscoveredOEBDataset) -> int:
    return 15 if _is_priority(item) else 80


def _is_priority(item: DiscoveredOEBDataset) -> bool:
    key = item.identity_key.lower()
    return any(hint in key for hint in PRIORITY_IDENTITY_HINTS)


def _unique_slug(existing: dict[str, SourceDataset], item: DiscoveredOEBDataset) -> str:
    base = f"oeb_{slugify(item.detail_path)}"
    if base not in existing:
        return base[:120]
    suffix = 2
    candidate = f"{base}_{suffix}"
    while candidate in existing:
        suffix += 1
        candidate = f"{base}_{suffix}"
    return candidate[:120]


def _ensure_categories(session: Session, publisher_id, datasets: list[DiscoveredOEBDataset]) -> dict[str, SourceCategory]:
    names = [
        ("applications", "Applications", 10),
        ("current_rates", "Current Rates", 20),
        ("historical_rates", "Historical Rates", 25),
        ("gis", "Service Areas", 30),
        ("complaints", "Complaints", 40),
        ("scorecard", "Scorecards", 50),
        ("rrr", "RRR", 60),
        ("customers_connections", "Customers & Connections", 61),
        ("demand_and_revenue", "Demand and Revenue", 62),
        ("utility_characteristics", "Utility Characteristics", 63),
        ("system_reliability", "System Reliability", 64),
        ("service_quality", "Service Quality", 65),
        ("major_event_response", "Major Event Response", 66),
        ("labour", "Labour", 67),
        ("capital", "Capital", 68),
        ("supply_and_delivery", "Supply and Delivery", 69),
        ("regulated_return", "Regulated Return", 70),
        ("leap", "LEAP", 71),
        ("billing_accuracy_public_safety", "Billing Accuracy / Public Safety", 72),
        ("other", "Other", 90),
    ]
    found = {}
    for slug, name, order in names:
        row = session.scalar(
            select(SourceCategory).where(SourceCategory.publisher_id == publisher_id, SourceCategory.slug == slug)
        )
        if row is None:
            row = SourceCategory(
                publisher_id=publisher_id,
                slug=slug,
                name=name,
                kind="subject",
                sort_order=order,
                active=True,
            )
            session.add(row)
            session.flush()
        found[slug] = row
    return found


def _replace_formats(session: Session, dataset_id, item: DiscoveredOEBDataset) -> None:
    existing = session.scalars(select(DatasetFormat).where(DatasetFormat.source_dataset_id == dataset_id)).all()
    have = {row.format_name: row for row in existing}
    urls = {entry.file_type: entry.url for entry in item.current_files}
    for fmt in dict.fromkeys(item.file_types or [entry.file_type for entry in item.current_files]):
        if not fmt or fmt == UNKNOWN:
            continue
        if fmt not in have:
            session.add(DatasetFormat(source_dataset_id=dataset_id, format_name=fmt, current_url=urls.get(fmt)))
        else:
            have[fmt].current_url = urls.get(fmt) or have[fmt].current_url


def _replace_files(session: Session, dataset_id, item: DiscoveredOEBDataset, now) -> None:
    existing = {
        row.url: row
        for row in session.scalars(select(DatasetFile).where(DatasetFile.source_dataset_id == dataset_id))
    }
    seen = set()
    for entry in item.current_files + item.archive_files:
        seen.add(entry.url)
        row = existing.get(entry.url)
        if row is None:
            session.add(
                DatasetFile(
                    source_dataset_id=dataset_id,
                    file_role=entry.file_role,
                    url=entry.url,
                    file_type=entry.file_type,
                    label=entry.label,
                    publication_date=entry.publication_date,
                    publication_version=entry.publication_version,
                    supersedes=entry.supersedes,
                    correction_notice=entry.correction_notice,
                    first_seen_at=now,
                    last_seen_at=now,
                )
            )
        else:
            row.file_role = entry.file_role
            row.file_type = entry.file_type
            row.label = entry.label or row.label
            row.publication_date = entry.publication_date or row.publication_date
            row.publication_version = entry.publication_version or row.publication_version
            row.supersedes = entry.supersedes or row.supersedes
            row.correction_notice = entry.correction_notice or row.correction_notice
            row.last_seen_at = now
            if row.first_seen_at is None:
                row.first_seen_at = now


def _ensure_category_map(session: Session, dataset_id, category_id) -> None:
    exists = session.scalar(
        select(DatasetCategoryMap).where(
            DatasetCategoryMap.source_dataset_id == dataset_id,
            DatasetCategoryMap.category_id == category_id,
        )
    )
    if exists is None:
        session.add(DatasetCategoryMap(source_dataset_id=dataset_id, category_id=category_id, is_primary=True))


def _upsert_prioritization(session: Session, record: SourceDataset, item: DiscoveredOEBDataset) -> None:
    row = session.get(SourcePrioritization, record.id)
    scores = _score(item, record)
    if row is None:
        row = SourcePrioritization(source_dataset_id=record.id, **scores)
        session.add(row)
    else:
        for key, value in scores.items():
            setattr(row, key, value)


def _score(item: DiscoveredOEBDataset, record: SourceDataset) -> dict:
    priority = _is_priority(item)
    family = infer_family(item.title)
    customer_value = 9.0 if priority else 5.0 if family in {"current_rates", "rrr"} else 3.0
    utility_entity = 10.0 if "212" in item.identity_key or "utility" in item.identity_key else (8.0 if family == "rrr" else 4.0)
    cross_pub = 9.0 if "2154" in item.identity_key or "2155" in item.identity_key else 6.0 if family == "rrr" else 2.0
    geo = 10.0 if "mapping" in item.identity_key else 3.0
    ref = 10.0 if "212" in item.identity_key or "mapping" in item.identity_key else 5.0
    hist = 8.0 if item.historical_start_year else 3.0
    richness = 9.0 if priority else 4.0
    stability = 8.0 if item.report_frequency in {"annually", "monthly", "daily"} else 5.0
    complexity = 7.0 if item.file_types == ["xml"] else 5.0
    dq_risk = 9.0 if item.blank_to_zero else 4.0
    impl = 8.0 if item.file_types == ["zip"] else 5.0
    refresh = {"daily": 10.0, "monthly": 7.0, "quarterly": 6.0, "annually": 5.0, "as_needed": 4.0}.get(
        item.report_frequency, 3.0
    )
    weighted = round(
        (
            customer_value * 0.12
            + cross_pub * 0.12
            + utility_entity * 0.12
            + hist * 0.08
            + richness * 0.10
            + geo * 0.06
            + ref * 0.10
            + 8.0 * 0.08
            + stability * 0.06
            + (10 - complexity) * 0.04
            + (10 - dq_risk) * 0.04
            + (10 - impl) * 0.04
            + refresh * 0.04
        ),
        2,
    )
    band = "P1" if weighted >= 7.5 else "P2" if weighted >= 5.5 else "P3"
    return {
        "customer_relevance": customer_value,
        "customer_value": customer_value,
        "product_relevance": 8.0 if priority else 3.0,
        "commercial_potential": 8.5 if priority else 3.0,
        "historical_depth": hist,
        "refresh_frequency_score": refresh,
        "source_stability": stability,
        "data_quality_score": 10 - dq_risk,
        "integration_value": cross_pub,
        "semantic_value": richness,
        "implementation_complexity": impl,
        "maintenance_complexity": complexity,
        "cross_publisher_value": cross_pub,
        "utility_entity_value": utility_entity,
        "metric_richness": richness,
        "geographic_value": geo,
        "reference_data_value": ref,
        "schema_complexity": complexity,
        "data_quality_risk": dq_risk,
        "weighted_score": weighted,
        "priority_band": band,
        "notes": "Score recommends future ingestion. It does not trigger ingestion.",
    }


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


def load_detail_html_from_dir(directory, datasets: list[DiscoveredOEBDataset]) -> dict[str, str]:
    from pathlib import Path

    root = Path(directory)
    mapping: dict[str, str] = {}
    for item in datasets:
        path = root / f"{item.detail_path}.html"
        if path.exists():
            mapping[item.detail_path] = path.read_text(encoding="utf-8")
    return mapping
