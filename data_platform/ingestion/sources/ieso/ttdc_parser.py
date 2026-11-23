"""Parse IESO Transmission Tariff Peak System Demand HTML (preliminary/final).

Verified 2026-08-26 from PUB_TTDC-PeakSystemDemand-Prelim.html:

  Peak System Demand Data table:
    Trading Date, Trading Hour, Quantity(kw), Report Type
  Hourly Sums Data table:
    Trading Date, Trading Hour, Quantity(kw)

These are not Real-time Ontario Demand. Quantity is published in kW.
system_demand_mw is Ask Bhalo [D] = quantity_kw / 1000.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from html.parser import HTMLParser

from data_platform.exceptions import InvalidSourceContentError
from data_platform.ingestion.sources.ieso.time_model import EST

SOURCE_FIELD_NAMES = {
    "published_at": "header timestamp",
    "trading_date": "Trading Date",
    "trading_hour": "Trading Hour",
    "quantity_kw": "Quantity(kw)",
    "report_type": "Report Type",
}

_DATE = re.compile(r"^(\d{4})/(\d{2})/(\d{2})$")
_TS = re.compile(r"(\d{4})/(\d{2})/(\d{2})\s+(\d{2}):(\d{2})")


class _TableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tables: list[list[list[str]]] = []
        self._table: list[list[str]] | None = None
        self._row: list[str] | None = None
        self._cell: list[str] | None = None
        self._capture = False

    def handle_starttag(self, tag, attrs):
        name = tag.lower()
        if name == "table":
            self._table = []
        elif name == "tr" and self._table is not None:
            self._row = []
        elif name == "td" and self._row is not None:
            self._cell = []
            self._capture = True

    def handle_endtag(self, tag):
        name = tag.lower()
        if name == "td" and self._cell is not None and self._row is not None:
            self._row.append("".join(self._cell).strip())
            self._cell = None
            self._capture = False
        elif name == "tr" and self._row is not None and self._table is not None:
            if any(self._row):
                self._table.append(self._row)
            self._row = None
        elif name == "table" and self._table is not None:
            if self._table:
                self.tables.append(self._table)
            self._table = None

    def handle_data(self, data):
        if self._capture and self._cell is not None:
            self._cell.append(data)


@dataclass
class ParsedTtdcReport:
    published_at: datetime | None
    status: str
    peak_rows: list[dict] = field(default_factory=list)
    hourly_rows: list[dict] = field(default_factory=list)


def _parse_date(raw: str) -> date | None:
    match = _DATE.match(raw.strip())
    if not match:
        return None
    return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))


def _parse_kw(raw: str) -> float | None:
    cleaned = raw.replace(",", "").replace(" ", "")
    if not cleaned:
        return None
    return float(cleaned)


def kw_to_mw(quantity_kw):
    if quantity_kw is None:
        return None
    return float(quantity_kw) / 1000.0


def adjustment_mw(final_mw, preliminary_mw):
    if final_mw is None or preliminary_mw is None:
        return None
    return float(final_mw) - float(preliminary_mw)


def adjustment_pct(adj_mw, preliminary_mw):
    if adj_mw is None or preliminary_mw in (None, 0, 0.0):
        return None
    return float(adj_mw) / float(preliminary_mw) * 100.0


def distance_from_peak_mw(monthly_peak_mw, hourly_mw):
    if monthly_peak_mw is None or hourly_mw is None:
        return None
    return float(monthly_peak_mw) - float(hourly_mw)


def distance_from_peak_pct(distance_mw, monthly_peak_mw):
    if distance_mw is None or monthly_peak_mw in (None, 0, 0.0):
        return None
    return float(distance_mw) / float(monthly_peak_mw) * 100.0


def parse_ttdc_html(payload: bytes, *, status: str) -> ParsedTtdcReport:
    try:
        text = payload.decode("utf-8")
    except UnicodeDecodeError:
        text = payload.decode("latin-1")
    parser = _TableParser()
    parser.feed(text)
    published_at = None
    match = _TS.search(text)
    if match:
        published_at = datetime(
            int(match.group(1)), int(match.group(2)), int(match.group(3)),
            int(match.group(4)), int(match.group(5)), tzinfo=EST,
        )
    peak_rows: list[dict] = []
    hourly_rows: list[dict] = []
    for table in parser.tables:
        titles = {" ".join(row).upper() for row in table[:3]}
        blob = " | ".join(titles)
        if "PEAK SYSTEM DEMAND DATA" in blob and "HOURLY SUMS DATA" not in blob:
            for row in table:
                if len(row) < 3 or row[0] in {"Trading Date", "."}:
                    continue
                trading_date = _parse_date(row[0])
                if trading_date is None:
                    continue
                try:
                    hour = int(row[1])
                except ValueError:
                    continue
                peak_rows.append(
                    {
                        "trading_date": trading_date,
                        "hour_ending": hour,
                        "quantity_kw": _parse_kw(row[2]),
                        "report_type": (row[3].strip().upper() if len(row) > 3 else status),
                        "row_kind": "PEAK",
                    }
                )
        elif "HOURLY SUMS DATA" in blob:
            for row in table:
                if len(row) < 3 or row[0] in {"Trading Date", "."}:
                    continue
                trading_date = _parse_date(row[0])
                if trading_date is None:
                    continue
                try:
                    hour = int(row[1])
                except ValueError:
                    continue
                hourly_rows.append(
                    {
                        "trading_date": trading_date,
                        "hour_ending": hour,
                        "quantity_kw": _parse_kw(row[2]),
                        "report_type": status,
                        "row_kind": "HOURLY",
                    }
                )
    if not peak_rows and not hourly_rows:
        raise InvalidSourceContentError("TTDC HTML contained no Trading Date rows.")
    return ParsedTtdcReport(published_at=published_at, status=status, peak_rows=peak_rows, hourly_rows=hourly_rows)
