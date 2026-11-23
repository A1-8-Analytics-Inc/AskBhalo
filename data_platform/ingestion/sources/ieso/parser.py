from __future__ import annotations

import re
from io import StringIO

import polars as pl

from data_platform.exceptions import InvalidSourceContentError, ParseError, UnexpectedSchemaError
from data_platform.hashing import schema_fingerprint
from data_platform.ingestion.base.types import SourceValidationResult

REQUIRED_COLUMNS = ("Date", "Hour", "Market Demand", "Ontario Demand")
HEADER_PREFIX = "Date,Hour,Market Demand,Ontario Demand"


def decode_payload(payload: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1252"):
        try:
            return payload.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise InvalidSourceContentError("Source artifact is not valid UTF-8 or Windows-1252 text.")


def find_header_index(lines: list[str]) -> int:
    for index, line in enumerate(lines):
        if line.strip().startswith(HEADER_PREFIX):
            return index
    raise UnexpectedSchemaError(
        "IESO demand CSV is missing the expected header "
        "'Date,Hour,Market Demand,Ontario Demand'."
    )


def extract_created_at(lines: list[str]) -> str | None:
    for line in lines[:8]:
        match = re.search(r"Created at\s+(.+?)(?:,|$)", line, flags=re.IGNORECASE)
        if match:
            return match.group(1).strip().strip(",")
    return None


def validate_ieso_demand_csv(payload: bytes) -> SourceValidationResult:
    errors: list[str] = []
    warnings: list[str] = []
    try:
        text = decode_payload(payload)
    except InvalidSourceContentError as exc:
        return SourceValidationResult(ok=False, errors=[str(exc)], warnings=[])

    if not text.strip():
        return SourceValidationResult(ok=False, errors=["Source artifact is empty."], warnings=[])

    lines = text.splitlines()
    try:
        header_idx = find_header_index(lines)
    except UnexpectedSchemaError as exc:
        return SourceValidationResult(ok=False, errors=[str(exc)], warnings=[])

    header_line = lines[header_idx].strip()
    columns = [c.strip() for c in header_line.split(",")]
    missing = [col for col in REQUIRED_COLUMNS if col not in columns]
    if missing:
        errors.append(f"Missing required columns: {missing}")

    extra = [col for col in columns if col and col not in REQUIRED_COLUMNS]
    if extra:
        warnings.append(f"Unexpected extra columns present: {extra}")

    data_lines = [line for line in lines[header_idx + 1 :] if line.strip()]
    if not data_lines:
        errors.append("CSV header found but no data rows were present.")

    return SourceValidationResult(
        ok=not errors,
        errors=errors,
        warnings=warnings,
        header_line=header_line,
        schema_fingerprint=schema_fingerprint(header_line),
        created_at_source=extract_created_at(lines),
    )


def parse_ieso_demand_csv(payload: bytes) -> pl.DataFrame:
    text = decode_payload(payload)
    lines = text.splitlines()
    header_idx = find_header_index(lines)
    body = "\n".join(lines[header_idx:])
    try:
        frame = pl.read_csv(
            StringIO(body),
            try_parse_dates=False,
            infer_schema_length=0,
        )
    except Exception as exc:
        raise ParseError(f"Failed to parse IESO demand CSV: {exc}") from exc

    rename_map = {col: col.strip() for col in frame.columns}
    frame = frame.rename(rename_map)
    missing = [col for col in REQUIRED_COLUMNS if col not in frame.columns]
    if missing:
        raise UnexpectedSchemaError(f"Parsed CSV missing required columns: {missing}")

    return (
        frame.select(list(REQUIRED_COLUMNS))
        .rename(
            {
                "Date": "source_date",
                "Hour": "source_hour",
                "Market Demand": "source_market_demand",
                "Ontario Demand": "source_ontario_demand",
            }
        )
        .with_row_index("source_row_number", offset=header_idx + 2)
    )


def count_ieso_demand_data_rows(payload: bytes) -> int:
    text = decode_payload(payload)
    lines = text.splitlines()
    header_idx = find_header_index(lines)
    return sum(1 for line in lines[header_idx + 1 :] if line.strip())
