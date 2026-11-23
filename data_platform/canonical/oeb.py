"""Persist OEB RRR records into standardized and curated tables."""

from __future__ import annotations

from datetime import datetime, timezone
from statistics import median

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from data_platform.governance.zero_semantics import UNKNOWN_ZERO_ORIGIN
from data_platform.ingestion.sources.oeb.rrr_fields import DIMENSION_FIELDS, FIELD_MAPS, RRR_TARGETS, normalize_rate_class_label
from data_platform.ingestion.sources.oeb.rrr_xml import OebRrrRecord, parse_number, parse_year
from data_platform.master_data.identity import normalize_org_name
from data_platform.master_data.resolution import MATCHED, UNMATCHED, resolve_organization
from data_platform.models.oeb import (
    CuratedOebBenchmark,
    CuratedOebCustomerConnection,
    CuratedOebDemandConsumption,
    CuratedOebDistributorProfile,
    CuratedOebReliability,
    CuratedOebServiceQuality,
    StandardizedOebRrrObservation,
)
from data_platform.models.organization import Organization, RateClass, ServiceTerritory

FORMULA_VERSION = "1.0.0"
BLANK_TO_ZERO = "BLANK_TO_ZERO"
BENCHMARK_POPULATION = "ALL ELIGIBLE ONTARIO ELECTRICITY DISTRIBUTORS"


def persist_oeb_records(
    session: Session,
    *,
    spec: dict,
    dataset,
    ingestion,
    version,
    artifact,
    records: list[OebRrrRecord],
) -> int:
    identity = spec["identity_key"]
    field_map = FIELD_MAPS[identity]
    now = datetime.now(timezone.utc)
    rate_classes = _rate_class_index(session)
    org_cache: dict[str, object] = {}
    inserted = 0
    nested = session.begin_nested()
    try:
        for record in records:
            inserted += _persist_record(
                session,
                spec=spec,
                dataset=dataset,
                ingestion=ingestion,
                version=version,
                artifact=artifact,
                record=record,
                field_map=field_map,
                rate_classes=rate_classes,
                org_cache=org_cache,
                now=now,
            )
        nested.commit()
    except Exception:
        nested.rollback()
        raise
    _mark_latest_republication(session, dataset.id)
    return inserted


def rematerialize_oeb_products(session: Session) -> None:
    _materialize_profile(session)
    _materialize_customers(session)
    _materialize_demand(session)
    _materialize_reliability(session)
    _materialize_service_quality(session)
    session.flush()
    _materialize_benchmark(session)
    session.flush()


def _persist_record(session, *, spec, dataset, ingestion, version, artifact, record, field_map, rate_classes, org_cache, now) -> int:
    fields = record.fields
    year = parse_year(fields.get("Year"))
    current_name = fields.get("Current_Company_Name") or fields.get("Current_Company_Name_")
    historical_name = fields.get("Historical_Company_Name")
    rate_source = fields.get("Rate_Class") or fields.get("Rate_Class_-_Generic") or ""
    rate_id = _match_rate_class(rate_classes, rate_source)
    cause = fields.get("Cause_of_Interruption") or ""
    grain_flag = fields.get("Customer_or_Connections") or ""
    resolution = _resolve(session, org_cache, historical_name or current_name or "", spec["identity_key"])
    status = getattr(resolution, "status", UNMATCHED) if resolution is not None else UNMATCHED
    org_id = getattr(resolution, "suggested_organization_id", None) if status == MATCHED else None
    if status == MATCHED and org_id is None:
        org_id = _lookup_org_id(session, historical_name or current_name)
    blank = spec["blank_to_zero"]
    count = 0
    for source_field, raw in fields.items():
        mapped = field_map.get(source_field)
        if mapped is None:
            continue
        canonical, unit, is_measure = mapped
        if source_field in DIMENSION_FIELDS and not is_measure:
            continue
        numeric = parse_number(raw) if is_measure or source_field == "Year" else None
        session.add(
            StandardizedOebRrrObservation(
                source_dataset_id=dataset.id,
                source_ingestion_id=ingestion.id,
                source_report_version_id=version.id,
                raw_artifact_id=artifact.id if artifact else None,
                source_family=spec["family"],
                reporting_year=year,
                publication_folder=record.publication_folder or "root",
                republication_sequence=record.republication_sequence,
                source_file_identity=record.source_file_identity or version.source_file_name,
                current_company_name=current_name or "",
                historical_company_name=historical_name or "",
                organization_id=org_id,
                resolution_status=status,
                rate_class_source=rate_source or "",
                rate_class_id=rate_id,
                customer_or_connections=grain_flag or "",
                cause_of_interruption=cause or "",
                source_field_name=source_field,
                canonical_field=canonical,
                value_text=raw,
                value_numeric=numeric,
                unit=unit,
                grain=spec["grain"],
                source_value_status="PUBLISHED",
                zero_semantics=UNKNOWN_ZERO_ORIGIN if blank and is_measure and numeric == 0 else None,
                publisher_transformation=BLANK_TO_ZERO if blank else None,
                quality_status="ingested",
                is_latest_republication=False,
                created_at=now,
            )
        )
        count += 1
    return count


def _lookup_org_id(session: Session, name: str | None):
    if not name or not name.strip():
        return None
    text = name.strip()
    row = session.scalar(select(Organization).where(Organization.legal_name == text))
    if row is not None:
        return row.id
    target = normalize_org_name(text)
    for row in session.scalars(select(Organization)).all():
        if normalize_org_name(row.legal_name) == target:
            return row.id
        if row.operating_name and normalize_org_name(row.operating_name) == target:
            return row.id
        if row.display_name and normalize_org_name(row.display_name) == target:
            return row.id
    return None


def _resolve(session: Session, cache: dict, name: str, dataset_key: str):
    key = name.strip().casefold()
    if key in cache:
        return cache[key]
    if not name.strip():
        cache[key] = None
        return None
    row = resolve_organization(session, name, source_publisher="oeb", source_dataset=dataset_key, persist=True)
    cache[key] = row
    return row


def _rate_class_index(session: Session) -> dict[str, object]:
    index = {}
    for row in session.scalars(select(RateClass)).all():
        index[row.canonical_name.casefold()] = row
        index[row.display_name.casefold()] = row
    return index


def _match_rate_class(index: dict, source: str | None):
    label = normalize_rate_class_label(source)
    if not label:
        return None
    row = index.get(label.casefold())
    return row.id if row else None


def _mark_latest_republication(session: Session, dataset_id) -> None:
    """Latest republication is per reporting year, not one sequence for the dataset.

    Archive folder 2022 (sequence 1) remains the current view for reporting year
    2022 until a later republication also contains that year.
    """
    rows = session.scalars(
        select(StandardizedOebRrrObservation).where(StandardizedOebRrrObservation.source_dataset_id == dataset_id)
    ).all()
    best: dict[int | None, int] = {}
    for row in rows:
        seq = row.republication_sequence or 0
        year = row.reporting_year
        best[year] = max(best.get(year, -1), seq)
    for row in rows:
        row.is_latest_republication = (row.republication_sequence or 0) == best.get(row.reporting_year, -1)


def _latest(session: Session, family: str):
    return session.scalars(
        select(StandardizedOebRrrObservation).where(
            StandardizedOebRrrObservation.source_family == family,
            StandardizedOebRrrObservation.is_latest_republication.is_(True),
        )
    ).all()


def _is_total_cause(cause: str | None) -> bool:
    text = (cause or "").strip().casefold()
    return text in {"all", "total", "all causes", "total interruptions", "all interruption causes"}


def _pct(current, prior) -> float | None:
    if current is None or prior is None or prior == 0:
        return None
    return (float(current) - float(prior)) / float(prior) * 100.0


def _materialize_profile(session: Session) -> None:
    session.execute(delete(CuratedOebDistributorProfile))
    years = session.execute(
        select(
            StandardizedOebRrrObservation.organization_id,
            func.min(StandardizedOebRrrObservation.reporting_year),
            func.max(StandardizedOebRrrObservation.reporting_year),
            func.count(func.distinct(StandardizedOebRrrObservation.source_file_identity)),
        )
        .where(StandardizedOebRrrObservation.organization_id.is_not(None))
        .group_by(StandardizedOebRrrObservation.organization_id)
    ).all()
    year_map = {row[0]: row for row in years}
    orgs = session.scalars(select(Organization).where(Organization.organization_type == "electricity_distributor")).all()
    org_by_id = {row.id: row for row in orgs}
    for org in orgs:
        successor = org_by_id.get(org.successor_organization_id) if org.successor_organization_id else None
        predecessor = org_by_id.get(org.predecessor_organization_id) if org.predecessor_organization_id else None
        coverage = year_map.get(org.id)
        territory = session.scalar(select(ServiceTerritory).where(ServiceTerritory.organization_id == org.id))
        aliases = ", ".join(sorted({alias.alias for alias in org.aliases if alias.status == "active"}))
        session.add(
            CuratedOebDistributorProfile(
                organization_id=org.id,
                legal_name=org.legal_name,
                display_name=org.display_name,
                current_status=org.current_status,
                historical_names=aliases or None,
                successor_name=successor.display_name if successor else None,
                predecessor_name=predecessor.display_name if predecessor else None,
                generic_rate_classes="Residential, GS < 50 kW, GS ≥ 50 kW, Large User, Embedded Distributor(s), Sentinel Lighting, Street Lighting, Sub Transmission, Unmetered Scattered Load",
                service_territory=territory.name if territory else "Ontario electricity distributor service areas",
                available_start_year=coverage[1] if coverage else None,
                available_end_year=coverage[2] if coverage else None,
                latest_reporting_year=coverage[2] if coverage else None,
                republication_count=int(coverage[3]) if coverage else 0,
                quality_status="validated",
            )
        )


def _materialize_customers(session: Session) -> None:
    session.execute(delete(CuratedOebCustomerConnection))
    now = datetime.now(timezone.utc)
    rows = [row for row in _latest(session, "customers_connections") if row.canonical_field == "total_customers_or_connections"]
    grouped = {}
    for row in rows:
        key = (row.organization_id, row.reporting_year, row.rate_class_id, row.customer_or_connections, row.source_report_version_id)
        grouped[key] = row
    totals = {}
    for key, row in grouped.items():
        mix_key = (row.organization_id, row.reporting_year, row.customer_or_connections)
        totals[mix_key] = totals.get(mix_key, 0.0) + float(row.value_numeric or 0)
    prior = {
        (row.organization_id, row.reporting_year, row.rate_class_id, row.customer_or_connections): row.value_numeric
        for row in grouped.values()
    }
    for row in grouped.values():
        previous = prior.get((row.organization_id, (row.reporting_year or 0) - 1, row.rate_class_id, row.customer_or_connections))
        mix_den = totals.get((row.organization_id, row.reporting_year, row.customer_or_connections))
        growth = _pct(row.value_numeric, previous)
        session.add(
            CuratedOebCustomerConnection(
                source_dataset_id=row.source_dataset_id,
                source_report_version_id=row.source_report_version_id,
                raw_artifact_id=row.raw_artifact_id,
                organization_id=row.organization_id,
                organization_name=row.current_company_name,
                historical_company_name=row.historical_company_name,
                resolution_status=row.resolution_status,
                reporting_year=row.reporting_year or 0,
                rate_class_id=row.rate_class_id,
                rate_class=row.rate_class_source,
                customer_or_connections=row.customer_or_connections,
                total_count=row.value_numeric,
                customer_growth_pct=growth if (row.customer_or_connections or "").lower().startswith("customer") else None,
                connection_growth_pct=growth if "connection" in (row.customer_or_connections or "").lower() else None,
                rate_class_mix_pct=(float(row.value_numeric) / mix_den * 100.0) if row.value_numeric is not None and mix_den else None,
                zero_semantics=row.zero_semantics,
                publisher_transformation=row.publisher_transformation,
                is_latest_republication=True,
                quality_status="validated",
                formula_version=FORMULA_VERSION,
                created_at=now,
            )
        )


def _materialize_demand(session: Session) -> None:
    session.execute(delete(CuratedOebDemandConsumption))
    now = datetime.now(timezone.utc)
    rows = _latest(session, "demand_consumption")
    grouped: dict[tuple, dict] = {}
    for row in rows:
        key = (row.organization_id, row.reporting_year, row.rate_class_id, row.customer_or_connections, row.source_report_version_id)
        bucket = grouped.setdefault(
            key,
            {
                "row": row,
                "consumption_kwh": None,
                "demand_kw": None,
            },
        )
        if row.canonical_field == "metered_consumption_kwh":
            bucket["consumption_kwh"] = row.value_numeric
        if row.canonical_field == "billing_demand_kw":
            bucket["demand_kw"] = row.value_numeric
    cons_totals = {}
    prior = {}
    for key, bucket in grouped.items():
        org, year, rate, grain, _version = key
        cons_totals[(org, year, grain)] = cons_totals.get((org, year, grain), 0.0) + float(bucket["consumption_kwh"] or 0)
        prior[(org, year, rate, grain)] = bucket
    for key, bucket in grouped.items():
        row = bucket["row"]
        prev = prior.get((row.organization_id, (row.reporting_year or 0) - 1, row.rate_class_id, row.customer_or_connections))
        mix_den = cons_totals.get((row.organization_id, row.reporting_year, row.customer_or_connections))
        kwh = bucket["consumption_kwh"]
        session.add(
            CuratedOebDemandConsumption(
                source_dataset_id=row.source_dataset_id,
                source_report_version_id=row.source_report_version_id,
                raw_artifact_id=row.raw_artifact_id,
                organization_id=row.organization_id,
                organization_name=row.current_company_name,
                historical_company_name=row.historical_company_name,
                resolution_status=row.resolution_status,
                reporting_year=row.reporting_year or 0,
                rate_class_id=row.rate_class_id,
                rate_class=row.rate_class_source,
                customer_or_connections=row.customer_or_connections,
                consumption_kwh=kwh,
                consumption_mwh=(float(kwh) / 1000.0) if kwh is not None else None,
                demand_kw=bucket["demand_kw"],
                yoy_consumption_growth_pct=_pct(kwh, prev["consumption_kwh"] if prev else None),
                yoy_demand_growth_pct=_pct(bucket["demand_kw"], prev["demand_kw"] if prev else None),
                rate_class_consumption_mix_pct=(float(kwh) / mix_den * 100.0) if kwh is not None and mix_den else None,
                unit_consumption="kWh",
                unit_demand="kW",
                zero_semantics=row.zero_semantics,
                publisher_transformation=row.publisher_transformation,
                is_latest_republication=True,
                quality_status="validated",
                formula_version=FORMULA_VERSION,
                created_at=now,
            )
        )


def _materialize_reliability(session: Session) -> None:
    session.execute(delete(CuratedOebReliability))
    now = datetime.now(timezone.utc)
    rows = _latest(session, "reliability")
    grouped: dict[tuple, dict] = {}
    for row in rows:
        key = (row.organization_id, row.reporting_year, row.cause_of_interruption, row.source_report_version_id)
        bucket = grouped.setdefault(key, {"row": row})
        if row.canonical_field:
            bucket[row.canonical_field] = row.value_numeric
    totals = {}
    for key, bucket in grouped.items():
        org, year, cause, version = key
        count = float(bucket.get("interruption_count") or 0)
        slot = totals.setdefault((org, year, version), {"total_row": None, "sum_non_total": 0.0})
        if _is_total_cause(cause):
            slot["total_row"] = count
        else:
            slot["sum_non_total"] += count
    prior = {(k[0], k[1], k[2]): v for k, v in grouped.items()}
    for key, bucket in grouped.items():
        row = bucket["row"]
        saidi = bucket.get("saidi_total")
        saifi = bucket.get("saifi_total")
        caidi = (float(saidi) / float(saifi)) if saidi is not None and saifi not in (None, 0) else None
        prev = prior.get((row.organization_id, (row.reporting_year or 0) - 1, row.cause_of_interruption))
        prev_caidi = None
        if prev:
            ps, pf = prev.get("saidi_total"), prev.get("saifi_total")
            prev_caidi = (float(ps) / float(pf)) if ps is not None and pf not in (None, 0) else None
        den_slot = totals.get((row.organization_id, row.reporting_year, row.source_report_version_id)) or {}
        den = den_slot.get("total_row") if den_slot.get("total_row") not in (None, 0) else den_slot.get("sum_non_total")
        count = bucket.get("interruption_count")
        share = None
        if count is not None and den and not _is_total_cause(row.cause_of_interruption):
            share = float(count) / float(den) * 100.0
        session.add(
            CuratedOebReliability(
                source_dataset_id=row.source_dataset_id,
                source_report_version_id=row.source_report_version_id,
                raw_artifact_id=row.raw_artifact_id,
                organization_id=row.organization_id,
                organization_name=row.current_company_name,
                historical_company_name=row.historical_company_name,
                resolution_status=row.resolution_status,
                reporting_year=row.reporting_year or 0,
                cause_of_interruption=row.cause_of_interruption,
                saidi_total=saidi,
                saifi_total=saifi,
                caidi=caidi,
                interruption_count=count,
                customer_interruptions=bucket.get("customer_interruptions"),
                customer_hours=bucket.get("customer_hours"),
                yoy_saidi_change=(float(saidi) - float(prev["saidi_total"])) if saidi is not None and prev and prev.get("saidi_total") is not None else None,
                yoy_saifi_change=(float(saifi) - float(prev["saifi_total"])) if saifi is not None and prev and prev.get("saifi_total") is not None else None,
                yoy_caidi_change=(caidi - prev_caidi) if caidi is not None and prev_caidi is not None else None,
                cause_share_pct=share,
                zero_semantics=row.zero_semantics,
                publisher_transformation=row.publisher_transformation,
                is_latest_republication=True,
                quality_status="validated",
                formula_version=FORMULA_VERSION,
                created_at=now,
            )
        )


def _materialize_service_quality(session: Session) -> None:
    session.execute(delete(CuratedOebServiceQuality))
    now = datetime.now(timezone.utc)
    rows = [row for row in _latest(session, "service_quality") if row.canonical_field and row.unit == "percent"]
    prior = {(row.organization_id, row.reporting_year, row.canonical_field): row.value_numeric for row in rows}
    for row in rows:
        previous = prior.get((row.organization_id, (row.reporting_year or 0) - 1, row.canonical_field))
        session.add(
            CuratedOebServiceQuality(
                source_dataset_id=row.source_dataset_id,
                source_report_version_id=row.source_report_version_id,
                raw_artifact_id=row.raw_artifact_id,
                organization_id=row.organization_id,
                organization_name=row.current_company_name,
                historical_company_name=row.historical_company_name,
                resolution_status=row.resolution_status,
                reporting_year=row.reporting_year or 0,
                measure_key=row.canonical_field,
                measure_value=row.value_numeric,
                unit="percent",
                yoy_change=(float(row.value_numeric) - float(previous)) if row.value_numeric is not None and previous is not None else None,
                zero_semantics=row.zero_semantics,
                publisher_transformation=row.publisher_transformation,
                is_latest_republication=True,
                quality_status="validated",
                formula_version=FORMULA_VERSION,
                created_at=now,
            )
        )


def _materialize_benchmark(session: Session) -> None:
    session.execute(delete(CuratedOebBenchmark))
    now = datetime.now(timezone.utc)
    series = []
    for row in session.scalars(select(CuratedOebCustomerConnection).where(CuratedOebCustomerConnection.resolution_status == MATCHED)).all():
        if row.customer_or_connections and row.customer_or_connections.lower().startswith("customer"):
            series.append(("customers", row.reporting_year, row.organization_id, row.organization_name, row.total_count, "count"))
        elif row.customer_or_connections and "connection" in row.customer_or_connections.lower():
            series.append(("connections", row.reporting_year, row.organization_id, row.organization_name, row.total_count, "count"))
    for row in session.scalars(select(CuratedOebDemandConsumption).where(CuratedOebDemandConsumption.resolution_status == MATCHED)).all():
        series.append(("consumption_kwh", row.reporting_year, row.organization_id, row.organization_name, row.consumption_kwh, "kWh"))
        series.append(("demand_kw", row.reporting_year, row.organization_id, row.organization_name, row.demand_kw, "kW"))
    for row in session.scalars(select(CuratedOebReliability).where(CuratedOebReliability.resolution_status == MATCHED)).all():
        if row.cause_of_interruption and row.cause_of_interruption.casefold() not in {"all", "total"}:
            continue
        series.append(("saidi", row.reporting_year, row.organization_id, row.organization_name, row.saidi_total, "hours_per_customer"))
        series.append(("saifi", row.reporting_year, row.organization_id, row.organization_name, row.saifi_total, "interruptions_per_customer"))
        series.append(("caidi", row.reporting_year, row.organization_id, row.organization_name, row.caidi, "hours_per_interruption"))
    buckets: dict[tuple, list] = {}
    for metric, year, org_id, name, value, unit in series:
        if org_id is None and name:
            org_id = _lookup_org_id(session, name)
        if org_id is None:
            continue
        buckets.setdefault((metric, year), []).append((org_id, name, value, unit))
    prior_values = {(metric, year, org_id): value for metric, year, org_id, _name, value, _unit in series}
    for (metric, year), members in buckets.items():
        present = [(org_id, name, float(value), unit) for org_id, name, value, unit in members if value is not None]
        missing = len(members) - len(present)
        values = sorted(item[2] for item in present)
        mid = median(values) if values else None
        ranked = sorted(present, key=lambda item: item[2], reverse=True)
        rank_map = {org_id: index + 1 for index, (org_id, _n, _v, _u) in enumerate(ranked)}
        n = len(present)
        for org_id, name, value, unit in present:
            below = sum(1 for item in values if item < value)
            percentile = (below / n * 100.0) if n else None
            session.add(
                CuratedOebBenchmark(
                    reporting_year=year,
                    metric_key=metric,
                    organization_id=org_id,
                    organization_name=name or "",
                    organization_value=value,
                    peer_median=mid,
                    peer_percentile=percentile,
                    rank_highest=rank_map.get(org_id),
                    yoy_change=_pct(value, prior_values.get((metric, year - 1, org_id))),
                    benchmark_population_definition=BENCHMARK_POPULATION,
                    benchmark_n=n,
                    excluded_count=missing,
                    unit=unit,
                    quality_status="validated",
                    formula_version=FORMULA_VERSION,
                    created_at=now,
                )
            )
