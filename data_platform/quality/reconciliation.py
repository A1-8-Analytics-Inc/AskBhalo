"""Record-count reconciliation for one ingestion.

Stewards should be able to answer: we received X records; why did only Y become curated?
"""

from __future__ import annotations

from dataclasses import dataclass, field

import polars as pl


@dataclass
class ReconciliationCounts:
    source_records_discovered: int = 0
    source_records_downloaded: int = 0
    source_records_parsed: int = 0
    source_records_parse_failed: int = 0
    source_records_standardized: int = 0
    source_records_standardization_failed: int = 0
    source_records_quality_rejected: int = 0
    source_records_duplicate: int = 0
    source_records_published: int = 0
    source_records_updated: int = 0
    source_records_unchanged: int = 0
    quality_origin: str = "UNKNOWN"
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "source_records_discovered": self.source_records_discovered,
            "source_records_downloaded": self.source_records_downloaded,
            "source_records_parsed": self.source_records_parsed,
            "source_records_parse_failed": self.source_records_parse_failed,
            "source_records_standardized": self.source_records_standardized,
            "source_records_standardization_failed": self.source_records_standardization_failed,
            "source_records_quality_rejected": self.source_records_quality_rejected,
            "source_records_duplicate": self.source_records_duplicate,
            "source_records_published": self.source_records_published,
            "source_records_updated": self.source_records_updated,
            "source_records_unchanged": self.source_records_unchanged,
            "quality_origin": self.quality_origin,
            "notes": self.notes,
        }


def is_standardizable_row(row: dict) -> bool:
    market_date = row.get("market_date")
    hour_ending = row.get("hour_ending")
    ontario = row.get("ontario_demand_mw")
    market = row.get("market_demand_mw")
    if market_date is None or hour_ending is None:
        return False
    try:
        hour = int(hour_ending)
    except (TypeError, ValueError):
        return False
    if hour < 1 or hour > 24:
        return False
    if ontario is None or market is None:
        return False
    return True


def split_standardized_frame(frame: pl.DataFrame) -> tuple[pl.DataFrame, pl.DataFrame, int]:
    """Return (valid unique grain, invalid rows, duplicate extra count)."""
    if frame.height == 0:
        return frame, frame, 0
    flags = [is_standardizable_row(row) for row in frame.iter_rows(named=True)]
    marked = frame.with_columns(pl.Series("_standardizable", flags))
    valid = marked.filter(pl.col("_standardizable")).drop("_standardizable")
    invalid = marked.filter(~pl.col("_standardizable")).drop("_standardizable")
    if valid.height == 0:
        return valid, invalid, 0
    grain_counts = valid.group_by(["market_date", "hour_ending"]).len()
    extras = grain_counts.filter(pl.col("len") > 1)
    duplicate_extra = int(extras.select((pl.col("len") - 1).sum()).item() or 0) if extras.height else 0
    unique_valid = valid.unique(subset=["market_date", "hour_ending"], keep="first")
    return unique_valid, invalid, duplicate_extra


def reconcile_parse(*, discovered: int, parsed: int) -> tuple[int, int]:
    parse_failed = max(discovered - parsed, 0)
    return parsed, parse_failed
