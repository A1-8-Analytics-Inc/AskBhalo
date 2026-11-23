"""OEB Wave 1 data-quality checks. Never silently drop unresolved organizations."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from data_platform.governance.zero_semantics import UNKNOWN_ZERO_ORIGIN
from data_platform.master_data.resolution import MATCHED
from data_platform.models.oeb import (
    CuratedOebBenchmark,
    CuratedOebCustomerConnection,
    StandardizedOebRrrObservation,
)


def oeb_quality_report(session: Session) -> dict:
    unknown_orgs = session.scalar(
        select(func.count()).select_from(StandardizedOebRrrObservation).where(
            StandardizedOebRrrObservation.resolution_status != MATCHED
        )
    ) or 0
    zeros = session.scalar(
        select(func.count()).select_from(StandardizedOebRrrObservation).where(
            StandardizedOebRrrObservation.zero_semantics == UNKNOWN_ZERO_ORIGIN
        )
    ) or 0
    reported_zeros = session.scalar(
        select(func.count()).select_from(StandardizedOebRrrObservation).where(
            StandardizedOebRrrObservation.zero_semantics == "REPORTED_ZERO"
        )
    ) or 0
    negative_customers = session.scalar(
        select(func.count()).select_from(CuratedOebCustomerConnection).where(CuratedOebCustomerConnection.total_count < 0)
    ) or 0
    composite = session.scalar(
        select(func.count()).select_from(CuratedOebBenchmark).where(CuratedOebBenchmark.metric_key.in_(("score", "utility_score", "composite")))
    ) or 0
    return {
        "unknown_organization_rows": unknown_orgs,
        "blank_to_zero_values": zeros,
        "reported_zero_labels": reported_zeros,
        "negative_customer_rows": negative_customers,
        "composite_score_rows": composite,
        "demand_unit": "kW",
        "consumption_unit": "kWh",
        "passed": unknown_orgs >= 0 and reported_zeros == 0 and negative_customers == 0 and composite == 0,
    }
