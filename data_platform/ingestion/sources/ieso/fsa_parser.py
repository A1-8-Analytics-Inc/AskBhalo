"""Parse IESO Hourly Electricity Consumption by FSA ZIP/CSV.

Live schema verified from PUB_HourlyConsumptionByFSA_202604_v1.csv:

  FSA, DATE, HOUR, CUSTOMER_TYPE, PRICE_PLAN, TOTAL_CONSUMPTION, PREMISE_COUNT

FSA codes are not always 3 characters. The publisher aggregates geography
for privacy (observed 2-character codes such as L6).
TOTAL_CONSUMPTION is kWh. Do not coerce blank/suppressed to zero.
"""

from __future__ import annotations

import csv
import io
import zipfile
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Iterator

FSA_COLUMNS = ("FSA", "DATE", "HOUR", "CUSTOMER_TYPE", "PRICE_PLAN", "TOTAL_CONSUMPTION", "PREMISE_COUNT")
FORMULA_VERSION = "1.0.0"


@dataclass(frozen=True)
class FsaZipProfile:
    member_names: tuple[str, ...]
    csv_member: str | None
    created_at: datetime | None
    source_period: str | None


def geographic_precision(code: str | None) -> str:
    if not code:
        return "UNKNOWN"
    length = len(code.strip())
    if length == 3:
        return "FSA"
    if length < 3:
        return "PRIVACY_AGGREGATED"
    return "PUBLISHER_AGGREGATE"


def source_value_status(*, consumption: str | None, premise: str | None) -> str:
    consumption_blank = consumption is None or consumption.strip() == ""
    premise_blank = premise is None or premise.strip() == ""
    if consumption_blank and premise_blank:
        return "SOURCE_BLANK"
    if consumption_blank:
        return "SUPPRESSED_OR_REMOVED"
    return "OBSERVED"


def parse_float(raw: str | None) -> float | None:
    if raw is None:
        return None
    value = raw.strip()
    if value == "":
        return None
    return float(value)


def parse_int(raw: str | None) -> int | None:
    if raw is None:
        return None
    value = raw.strip()
    if value == "":
        return None
    return int(float(value))


def profile_fsa_zip(payload: bytes) -> FsaZipProfile:
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        names = tuple(archive.namelist())
        csv_members = [name for name in names if name.lower().endswith(".csv")]
        csv_member = csv_members[0] if csv_members else None
        created_at = None
        source_period = None
        if csv_member:
            with archive.open(csv_member) as handle:
                for _ in range(8):
                    line = handle.readline().decode("utf-8", "replace").strip().lstrip("\\")
                    lowered = line.lower()
                    if lowered.startswith("created at"):
                        stamp = line[len("created at") :].strip()
                        try:
                            created_at = datetime.fromisoformat(stamp.replace(" ", "T"))
                            if created_at.tzinfo is None:
                                created_at = created_at.replace(tzinfo=timezone.utc)
                        except ValueError:
                            created_at = None
                    if lowered.startswith("for "):
                        source_period = line.split(" ", 1)[-1].strip()
        return FsaZipProfile(
            member_names=names,
            csv_member=csv_member,
            created_at=created_at,
            source_period=source_period,
        )


def iter_fsa_rows(payload: bytes) -> Iterator[dict]:
    profile = profile_fsa_zip(payload)
    if profile.csv_member is None:
        return
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        with archive.open(profile.csv_member) as handle:
            text = io.TextIOWrapper(handle, encoding="utf-8", errors="replace", newline="")
            header: list[str] | None = None
            reader_lines = iter(text)
            for line in reader_lines:
                stripped = line.lstrip()
                if stripped.startswith("\\") or stripped.startswith('"\\'):
                    continue
                header = next(csv.reader([line]))
                break
            if header is None:
                return
            normalized = [item.strip() for item in header]
            reader = csv.DictReader(reader_lines, fieldnames=normalized)
            for raw in reader:
                code = (raw.get("FSA") or "").strip()
                date_raw = (raw.get("DATE") or "").strip()
                hour_raw = (raw.get("HOUR") or "").strip()
                if not date_raw or not hour_raw:
                    continue
                consumption_raw = raw.get("TOTAL_CONSUMPTION")
                premise_raw = raw.get("PREMISE_COUNT")
                status = source_value_status(consumption=consumption_raw, premise=premise_raw)
                consumption_kwh = parse_float(consumption_raw) if status == "OBSERVED" else None
                yield {
                    "geographic_area_code": code or None,
                    "geographic_precision": geographic_precision(code),
                    "consumption_date": date.fromisoformat(date_raw),
                    "hour_ending": int(hour_raw),
                    "customer_type": (raw.get("CUSTOMER_TYPE") or "").strip() or None,
                    "price_plan": (raw.get("PRICE_PLAN") or "").strip() or None,
                    "total_consumption_kwh": consumption_kwh,
                    "premise_count": parse_int(premise_raw) if premise_raw and premise_raw.strip() else None,
                    "source_value_status": status,
                    "fsa_consumption_mwh": None if consumption_kwh is None else consumption_kwh / 1000.0,
                    "published_at": profile.created_at,
                    "source_period": profile.source_period,
                }


def kwh_to_mwh(kwh: float | None) -> float | None:
    if kwh is None:
        return None
    return float(kwh) / 1000.0


def share_pct(part: float | None, total: float | None) -> float | None:
    if part is None or total is None or total == 0:
        return None
    return float(part) / float(total) * 100.0


def peak_to_average_ratio(values: list[float]) -> float | None:
    valid = [float(item) for item in values if item is not None]
    if not valid:
        return None
    average = sum(valid) / len(valid)
    if average == 0:
        return None
    return max(valid) / average
