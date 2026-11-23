from __future__ import annotations

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

import httpx
import polars as pl

from data_platform.config import Settings, get_settings
from data_platform.exceptions import SourceUnavailableError
from data_platform.ingestion.base.adapter import SourceAdapter
from data_platform.ingestion.base.types import (
    AdapterMetadata,
    FetchRequest,
    FetchResult,
    SourceValidationResult,
)
from data_platform.ingestion.sources.ieso.parser import parse_ieso_demand_csv, validate_ieso_demand_csv
from data_platform.ingestion.sources.ieso.time_model import (
    hour_ending_to_intervals,
    source_record_reference,
)
from data_platform.logging import get_logger

logger = get_logger("ieso.demand")

ADAPTER_VERSION = "0.1.0"


class IESODemandAdapter(SourceAdapter):
    """Adapter for IESO Hourly Ontario and Market Demand (PUB_Demand)."""

    def __init__(self, settings: Settings | None = None, client: httpx.Client | None = None):
        self.settings = settings or get_settings()
        self._client = client

    def get_metadata(self) -> AdapterMetadata:
        return AdapterMetadata(
            adapter_id="ieso-demand",
            publisher_slug="ieso",
            source_dataset_slug="hourly_ontario_market_demand",
            version=ADAPTER_VERSION,
            description="Hourly Ontario Demand and Market Demand from IESO public CSV reports.",
        )

    def discover(self) -> dict:
        base = self.settings.ieso_demand_base_url.rstrip("/")
        return {
            "publisher": "Independent Electricity System Operator",
            "directory": "https://www.ieso.ca/Power-Data/Data-Directory",
            "listing": f"{base}/",
            "current": f"{base}/PUB_Demand.csv",
            "historical_pattern": f"{base}/PUB_Demand_{{year}}.csv",
            "historical_range": "2002-present",
            "format": "csv",
            "access_method": "http_get",
        }

    def fetch(self, request: FetchRequest) -> FetchResult:
        retrieved_at = datetime.now(timezone.utc)
        if request.local_path:
            path = Path(request.local_path)
            if not path.is_file():
                raise SourceUnavailableError(f"Local source file not found: {path}")
            payload = path.read_bytes()
            logger.info("ingestion_fetch_local", path=str(path), bytes=len(payload))
            return FetchResult(
                payload=payload,
                source_url=path.resolve().as_uri(),
                original_filename=path.name,
                retrieved_at=retrieved_at,
                content_type="text/csv",
            )

        url, filename = self._resolve_url(request)
        logger.info("ingestion_fetch_start", source_url=url, filename=filename)
        try:
            client = self._client or httpx.Client(
                timeout=self.settings.http_timeout_seconds,
                headers={"User-Agent": self.settings.http_user_agent},
                follow_redirects=True,
            )
            close_client = self._client is None
            try:
                response = client.get(url)
            finally:
                if close_client:
                    client.close()
        except httpx.HTTPError as exc:
            raise SourceUnavailableError(f"IESO demand source unavailable at {url}: {exc}") from exc

        if response.status_code >= 400:
            raise SourceUnavailableError(
                f"IESO demand source returned HTTP {response.status_code} for {url}"
            )

        source_modified_at = None
        last_modified = response.headers.get("Last-Modified")
        if last_modified:
            try:
                source_modified_at = parsedate_to_datetime(last_modified)
            except (TypeError, ValueError):
                source_modified_at = None

        logger.info(
            "ingestion_fetch_success",
            source_url=url,
            bytes=len(response.content),
            status_code=response.status_code,
        )
        return FetchResult(
            payload=response.content,
            source_url=str(response.url),
            original_filename=filename,
            retrieved_at=retrieved_at,
            content_type=response.headers.get("Content-Type"),
            http_etag=response.headers.get("ETag"),
            http_last_modified=last_modified,
            source_modified_at=source_modified_at,
        )

    def validate_source(self, payload: bytes) -> SourceValidationResult:
        return validate_ieso_demand_csv(payload)

    def parse(self, payload: bytes) -> pl.DataFrame:
        return parse_ieso_demand_csv(payload)

    def standardize(self, parsed: pl.DataFrame) -> pl.DataFrame:
        rows = []
        for row in parsed.iter_rows(named=True):
            market_date = _to_date(row["source_date"])
            hour_ending = _to_int(row["source_hour"])
            ontario = _to_float(row["source_ontario_demand"])
            market = _to_float(row["source_market_demand"])
            intervals = None
            reference = None
            if market_date is not None and hour_ending is not None and 1 <= hour_ending <= 24:
                intervals = hour_ending_to_intervals(market_date, hour_ending)
                reference = source_record_reference(market_date, hour_ending)
            rows.append(
                {
                    "market_date": market_date,
                    "hour_ending": hour_ending,
                    "ontario_demand_mw": ontario,
                    "market_demand_mw": market,
                    "interval_start_local": intervals["interval_start_local"] if intervals else None,
                    "interval_end_local": intervals["interval_end_local"] if intervals else None,
                    "interval_start_utc": intervals["interval_start_utc"] if intervals else None,
                    "interval_end_utc": intervals["interval_end_utc"] if intervals else None,
                    "timezone": intervals["timezone"] if intervals else "EST",
                    "source_row_number": int(row["source_row_number"]),
                    "source_record_reference": reference or f"{row['source_date']} HE{row['source_hour']}",
                    "source_date_raw": str(row["source_date"]),
                    "source_hour_raw": str(row["source_hour"]),
                    "source_ontario_demand_raw": str(row["source_ontario_demand"]),
                    "source_market_demand_raw": str(row["source_market_demand"]),
                }
            )
        if not rows:
            return pl.DataFrame(
                schema={
                    "market_date": pl.Date,
                    "hour_ending": pl.Int64,
                    "ontario_demand_mw": pl.Float64,
                    "market_demand_mw": pl.Float64,
                    "interval_start_local": pl.Datetime(time_zone="UTC"),
                    "interval_end_local": pl.Datetime(time_zone="UTC"),
                    "interval_start_utc": pl.Datetime(time_zone="UTC"),
                    "interval_end_utc": pl.Datetime(time_zone="UTC"),
                    "timezone": pl.String,
                    "source_row_number": pl.Int64,
                    "source_record_reference": pl.String,
                    "source_date_raw": pl.String,
                    "source_hour_raw": pl.String,
                    "source_ontario_demand_raw": pl.String,
                    "source_market_demand_raw": pl.String,
                }
            )
        return pl.DataFrame(rows)

    def _resolve_url(self, request: FetchRequest) -> tuple[str, str]:
        base = self.settings.ieso_demand_base_url.rstrip("/")
        if request.current:
            return f"{base}/PUB_Demand.csv", "PUB_Demand.csv"
        if request.year:
            return f"{base}/PUB_Demand_{request.year}.csv", f"PUB_Demand_{request.year}.csv"
        raise SourceUnavailableError("Fetch request must specify --current, --year, or --file.")


def _to_float(value) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if text == "" or text.lower() in {"na", "n/a", "null", "none"}:
        return None
    try:
        return float(text.replace(",", ""))
    except ValueError:
        return None


def _to_int(value) -> int | None:
    if value is None:
        return None
    text = str(value).strip()
    if text == "":
        return None
    try:
        return int(float(text))
    except ValueError:
        return None


def _to_date(value):
    if value is None:
        return None
    text = str(value).strip()
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        return None
