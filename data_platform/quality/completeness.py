"""Temporal completeness for hourly hour-ending series.

Expected counts are not `today × 24`. Closed intervals are evaluated against
the reporting calendar; open current periods are EXPECTED_PARTIAL.

Publisher lag (SOURCE_LAG) is distinct from Ask Bhalo processing lag (PROCESSING_LAG).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Iterable

from data_platform.ingestion.sources.ieso.time_model import EST
from data_platform.quality.publication import PublicationExpectation

COMPLETENESS_STATES = (
    "COMPLETE",
    "EXPECTED_PARTIAL",
    "SOURCE_LAG",
    "PROCESSING_LAG",
    "MISSING",
    "UNKNOWN",
)

# Historical alias written before Increment 02.1
_LEGACY_COMPLETENESS = {"LATE": "PROCESSING_LAG"}


def normalize_completeness_state(state: str | None) -> str | None:
    if state is None:
        return None
    return _LEGACY_COMPLETENESS.get(state, state)

ROOT_CAUSES = (
    "SOURCE_MISSING",
    "SOURCE_DUPLICATE",
    "SOURCE_MALFORMED",
    "PARSE_FAILURE",
    "STANDARDIZATION_FAILURE",
    "QUALITY_REJECTION",
    "KEY_COLLISION",
    "LOAD_FAILURE",
    "CURATION_FAILURE",
    "UNKNOWN",
)


def to_est(moment: datetime) -> datetime:
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(EST)


def latest_closed_hour(now: datetime) -> tuple[date, int]:
    """Last hour-ending whose interval has ended in EST.

    HE N on date D ends at D + N hours EST. At 13:00 EST, HE 13 is closed.
    At 00:30 EST, HE 24 of the previous market date is closed.
    """
    now_est = to_est(now)
    if now_est.hour == 0:
        return now_est.date() - timedelta(days=1), 24
    return now_est.date(), now_est.hour


def hour_interval_end(market_date: date, hour_ending: int) -> datetime:
    return datetime(market_date.year, market_date.month, market_date.day, tzinfo=EST) + timedelta(
        hours=hour_ending
    )


@dataclass
class MissingPeriod:
    market_date: date
    hour_ending: int
    completeness_state: str
    root_cause: str
    quality_origin: str
    notes: str | None = None

    def to_dict(self) -> dict:
        return {
            "market_date": self.market_date.isoformat(),
            "hour_ending": self.hour_ending,
            "completeness_state": self.completeness_state,
            "root_cause": self.root_cause,
            "quality_origin": self.quality_origin,
            "notes": self.notes,
        }


@dataclass
class CompletenessReport:
    completeness_state: str
    quality_origin: str
    expected_closed: int
    observed_closed: int
    expected_partial_count: int
    missing_count: int
    missing_periods: list[MissingPeriod] = field(default_factory=list)
    expected_partial_periods: list[MissingPeriod] = field(default_factory=list)
    frontier_date: date | None = None
    frontier_hour_ending: int | None = None
    latest_closed_date: date | None = None
    latest_closed_hour_ending: int | None = None
    timeliness_state: str | None = None
    details: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "completeness_state": self.completeness_state,
            "quality_origin": self.quality_origin,
            "expected_closed": self.expected_closed,
            "observed_closed": self.observed_closed,
            "expected_partial_count": self.expected_partial_count,
            "missing_count": self.missing_count,
            "missing_periods": [item.to_dict() for item in self.missing_periods],
            "expected_partial_periods": [item.to_dict() for item in self.expected_partial_periods],
            "frontier_date": self.frontier_date.isoformat() if self.frontier_date else None,
            "frontier_hour_ending": self.frontier_hour_ending,
            "latest_closed_date": self.latest_closed_date.isoformat() if self.latest_closed_date else None,
            "latest_closed_hour_ending": self.latest_closed_hour_ending,
            "timeliness_state": self.timeliness_state,
            "details": self.details,
        }


def evaluate_hourly_completeness(
    present: Iterable[tuple[date, int]],
    *,
    now: datetime,
    mode: str,
    expectation: PublicationExpectation,
    source_modified_at: datetime | None = None,
    last_successful_ingestion_at: datetime | None = None,
) -> CompletenessReport:
    present_set = {(d, int(h)) for d, h in present if d is not None and h is not None}
    closed_date, closed_he = latest_closed_hour(now)

    if not expectation.uses_hour_ending_1_24:
        return CompletenessReport(
            completeness_state="UNKNOWN",
            quality_origin="UNKNOWN",
            expected_closed=0,
            observed_closed=0,
            expected_partial_count=0,
            missing_count=0,
            latest_closed_date=closed_date,
            latest_closed_hour_ending=closed_he,
            details={"reason": "reporting_calendar_not_hour_ending_1_24"},
        )

    if not present_set:
        return CompletenessReport(
            completeness_state="UNKNOWN",
            quality_origin="UNKNOWN",
            expected_closed=0,
            observed_closed=0,
            expected_partial_count=0,
            missing_count=0,
            latest_closed_date=closed_date,
            latest_closed_hour_ending=closed_he,
            details={"reason": "no_observations"},
        )

    hours_per_day = expectation.hours_per_closed_day
    frontier_date, frontier_he = max(present_set)
    missing: list[MissingPeriod] = []
    expected_partial: list[MissingPeriod] = []
    expected_closed = 0
    observed_closed = 0

    min_date = min(d for d, _ in present_set)
    max_date = max(d for d, _ in present_set)

    use_closed_observed_range = mode == "historical" or (
        expectation.partial_period_policy == "treat_observed_range_closed"
    )
    if use_closed_observed_range:
        day = min_date
        while day <= max_date:
            for hour in range(1, hours_per_day + 1):
                expected_closed += 1
                if (day, hour) in present_set:
                    observed_closed += 1
                else:
                    missing.append(
                        MissingPeriod(
                            market_date=day,
                            hour_ending=hour,
                            completeness_state="MISSING",
                            root_cause="SOURCE_MISSING",
                            quality_origin="SOURCE",
                            notes="Closed reporting period is missing an expected hour-ending.",
                        )
                    )
            day += timedelta(days=1)
    else:
        day = min_date
        while day <= frontier_date:
            if day < frontier_date:
                hour_limit = hours_per_day
                open_after = 0
            else:
                hour_limit = frontier_he
                open_after = frontier_he + 1
            for hour in range(1, hour_limit + 1):
                expected_closed += 1
                if (day, hour) in present_set:
                    observed_closed += 1
                else:
                    missing.append(
                        MissingPeriod(
                            market_date=day,
                            hour_ending=hour,
                            completeness_state="MISSING",
                            root_cause="SOURCE_MISSING",
                            quality_origin="SOURCE",
                            notes="Hour is before the source frontier but absent from the artifact.",
                        )
                    )
            if open_after:
                for hour in range(open_after, hours_per_day + 1):
                    expected_partial.append(
                        MissingPeriod(
                            market_date=day,
                            hour_ending=hour,
                            completeness_state="EXPECTED_PARTIAL",
                            root_cause="UNKNOWN",
                            quality_origin="SOURCE",
                            notes="Reporting interval is still open or not yet in the published file.",
                        )
                    )
            day += timedelta(days=1)

    timeliness = classify_timeliness(
        now=now,
        frontier_date=frontier_date,
        frontier_hour_ending=frontier_he,
        source_modified_at=source_modified_at,
        last_successful_ingestion_at=last_successful_ingestion_at,
        expectation=expectation,
        mode=mode,
    )

    if missing:
        state = "MISSING"
        origin = "SOURCE"
    elif timeliness == "PROCESSING_LAG":
        state = "PROCESSING_LAG"
        origin = "BHALO"
    elif timeliness == "SOURCE_LAG":
        state = "SOURCE_LAG"
        origin = "SOURCE"
    elif expected_partial:
        state = "EXPECTED_PARTIAL"
        origin = "SOURCE"
    else:
        state = "COMPLETE"
        origin = "SOURCE"

    return CompletenessReport(
        completeness_state=state,
        quality_origin=origin,
        expected_closed=expected_closed,
        observed_closed=observed_closed,
        expected_partial_count=len(expected_partial),
        missing_count=len(missing),
        missing_periods=missing,
        expected_partial_periods=expected_partial,
        frontier_date=frontier_date,
        frontier_hour_ending=frontier_he,
        latest_closed_date=closed_date,
        latest_closed_hour_ending=closed_he,
        timeliness_state=timeliness,
        details={
            "mode": mode,
            "min_date": min_date.isoformat(),
            "max_date": max_date.isoformat(),
            "expectation": expectation.to_dict(),
        },
    )


def classify_timeliness(
    *,
    now: datetime,
    frontier_date: date,
    frontier_hour_ending: int,
    source_modified_at: datetime | None,
    last_successful_ingestion_at: datetime | None,
    expectation: PublicationExpectation,
    mode: str,
) -> str | None:
    """Distinguish publisher lag from Ask Bhalo processing lag.

    PROCESSING_LAG: the source looks current (recent source_modified_at) but Ask Bhalo's
    last successful ingestion is older than the freshness/complete-after window.

    SOURCE_LAG: the publisher's latest observation/file is older than
    expected_complete_after for a closed period.
    """
    if mode == "historical":
        return None

    now_est = to_est(now)
    frontier_end = hour_interval_end(frontier_date, frontier_hour_ending)
    age = now_est - frontier_end.astimezone(EST)

    source_age = None
    if source_modified_at is not None:
        source_age = now - (
            source_modified_at if source_modified_at.tzinfo else source_modified_at.replace(tzinfo=timezone.utc)
        )
    ingest_age = None
    if last_successful_ingestion_at is not None:
        ingest_age = now - (
            last_successful_ingestion_at
            if last_successful_ingestion_at.tzinfo
            else last_successful_ingestion_at.replace(tzinfo=timezone.utc)
        )

    complete_after = expectation.expected_complete_after
    pub_delay = expectation.expected_publication_delay

    if (
        source_age is not None
        and ingest_age is not None
        and source_age <= pub_delay
        and ingest_age > complete_after
    ):
        return "PROCESSING_LAG"

    if (
        source_modified_at is not None
        and last_successful_ingestion_at is not None
        and source_modified_at > last_successful_ingestion_at
        and ingest_age is not None
        and ingest_age > complete_after
    ):
        return "PROCESSING_LAG"

    if age > complete_after:
        if source_age is not None and source_age <= pub_delay:
            return "PROCESSING_LAG"
        return "SOURCE_LAG"

    return None


def present_keys_from_frame(frame) -> list[tuple[date, int]]:
    if frame is None or frame.height == 0:
        return []
    if "market_date" not in frame.columns or "hour_ending" not in frame.columns:
        return []
    keys = []
    for row in frame.select(["market_date", "hour_ending"]).unique().iter_rows(named=True):
        if row["market_date"] is None or row["hour_ending"] is None:
            continue
        keys.append((row["market_date"], int(row["hour_ending"])))
    return keys
