"""Publication expectation metadata consumed by the generic completeness engine.

IESO-specific values live on SourceDataset / CuratedAsset / DataProduct rows.
The engine must not hard-code publisher behaviour.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta


@dataclass(frozen=True)
class PublicationExpectation:
    reporting_frequency: str = "unknown"
    expected_publication_delay_hours: float = 24.0
    expected_complete_after_hours: float = 36.0
    market_timezone: str = "UTC"
    reporting_calendar: str = "unknown"
    partial_period_policy: str = "unknown"
    historical_completeness_policy: str = "unknown"
    hours_per_closed_day: int = 24

    @property
    def expected_publication_delay(self) -> timedelta:
        return timedelta(hours=self.expected_publication_delay_hours)

    @property
    def expected_complete_after(self) -> timedelta:
        return timedelta(hours=self.expected_complete_after_hours)

    @property
    def uses_hour_ending_1_24(self) -> bool:
        calendar = (self.reporting_calendar or "").lower()
        return calendar in {"ieso_hour_ending_1_24", "hour_ending_1_24"}

    def to_dict(self) -> dict:
        return {
            "reporting_frequency": self.reporting_frequency,
            "expected_publication_delay_hours": self.expected_publication_delay_hours,
            "expected_complete_after_hours": self.expected_complete_after_hours,
            "market_timezone": self.market_timezone,
            "reporting_calendar": self.reporting_calendar,
            "partial_period_policy": self.partial_period_policy,
            "historical_completeness_policy": self.historical_completeness_policy,
        }


# Seeded onto the ingested hourly demand CSV. Not imported by the generic evaluator
# as a special case — callers attach it via dataset metadata.
HOURLY_DEMAND_CSV_EXPECTATION = PublicationExpectation(
    reporting_frequency="hourly",
    expected_publication_delay_hours=24.0,
    expected_complete_after_hours=36.0,
    market_timezone="EST",
    reporting_calendar="ieso_hour_ending_1_24",
    partial_period_policy="expected_partial_after_source_frontier",
    historical_completeness_policy="flag_missing_closed_hours",
    hours_per_closed_day=24,
)


def expectation_from_dataset(dataset) -> PublicationExpectation:
    """Read publication metadata from a SourceDataset-like object."""
    return PublicationExpectation(
        reporting_frequency=getattr(dataset, "reporting_frequency", None)
        or getattr(dataset, "report_frequency", None)
        or "unknown",
        expected_publication_delay_hours=float(
            getattr(dataset, "expected_publication_delay_hours", None) or 24.0
        ),
        expected_complete_after_hours=float(
            getattr(dataset, "expected_complete_after_hours", None) or 36.0
        ),
        market_timezone=getattr(dataset, "market_timezone", None) or "UTC",
        reporting_calendar=getattr(dataset, "reporting_calendar", None) or "unknown",
        partial_period_policy=getattr(dataset, "partial_period_policy", None) or "unknown",
        historical_completeness_policy=getattr(dataset, "historical_completeness_policy", None)
        or "unknown",
    )
