"""IESO Hourly Ontario and Market Demand time semantics.

IESO Hourly Demand reports use hour-ending 1–24 on a market date.

Empirical observation of PUB_Demand_YYYY.csv: both DST transition dates
contain exactly 24 hours (HE 1–24), with no duplicated or omitted hour.
That is inconsistent with America/Toronto wall-clock hours (23 in spring,
25 in fall). Ask Bhalo therefore interprets IESO demand hours as
**Eastern Standard Time (UTC−5) year-round**, which is a documented IESO
market convention for several public reports.

Hour ending N on market date D:

* interval end   = D + N hours, EST
* interval start = interval end − 1 hour

HE 1  → 00:00–01:00 EST
HE 24 → 23:00–24:00 EST (end is next calendar date 00:00 EST)

America/Toronto (with DST) is the geographic timezone of Ontario but is
NOT used to construct these intervals. See ADR-005.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

EST = timezone(timedelta(hours=-5), name="EST")
IESO_TIMEZONE_NAME = "EST"
IESO_TIME_CONVENTION = "ieso_est_year_round"


def hour_ending_to_intervals(market_date: date, hour_ending: int) -> dict:
    if hour_ending < 1 or hour_ending > 24:
        raise ValueError(f"IESO hour ending must be 1–24, got {hour_ending}")

    interval_end_local = datetime(
        market_date.year,
        market_date.month,
        market_date.day,
        tzinfo=EST,
    ) + timedelta(hours=hour_ending)
    interval_start_local = interval_end_local - timedelta(hours=1)
    return {
        "timezone": IESO_TIMEZONE_NAME,
        "time_convention": IESO_TIME_CONVENTION,
        "interval_start_local": interval_start_local,
        "interval_end_local": interval_end_local,
        "interval_start_utc": interval_start_local.astimezone(timezone.utc),
        "interval_end_utc": interval_end_local.astimezone(timezone.utc),
    }


def source_record_reference(market_date: date, hour_ending: int) -> str:
    return f"{market_date.isoformat()} HE{hour_ending:02d}"
