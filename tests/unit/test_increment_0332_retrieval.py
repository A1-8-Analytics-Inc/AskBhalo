from datetime import date, datetime
from unittest.mock import MagicMock

import httpx
import pytest

from data_platform.canonical.demand_actual import aggregate_intervals
from data_platform.ingestion.retrieval import (
    DNS_FAILURE,
    HTTP_404,
    HTTP_5XX,
    SOURCE_UNAVAILABLE,
    bounded_http_get_bytes,
    classify_retrieval_failure,
    preflight_ieso_reports,
)
from data_platform.ingestion.sources.ieso.totals_parser import realtime_interval_bounds


def _interval(mw, number, *, version="v1", created=None, latest=True):
    bounds = realtime_interval_bounds(date(2026, 8, 25), 15, number)
    row = MagicMock()
    row.is_latest_known_version = latest
    row.ontario_demand_mw = mw
    row.quality_status = "validated"
    row.geography_id = "g"
    row.market_date = date(2026, 8, 25)
    row.hour_ending = 15
    row.interval_number = number
    row.interval_start_local = bounds["interval_start_local"]
    row.interval_end_local = bounds["interval_end_local"]
    row.source_dataset_id = "ds"
    row.source_report_version_id = version
    row.report_created_at = created or datetime(2026, 8, 25, 19, 0)
    row.retrieved_at = created or datetime(2026, 8, 25, 19, 0)
    row.created_at = created or datetime(2026, 8, 25, 19, 0)
    return row


def test_more_than_twelve_unique_rt_rows_are_not_complete():
    rows = [_interval(100 + n, n) for n in range(1, 16)]
    hour = aggregate_intervals(rows)[0]
    assert hour["actual_interval_count"] == 15
    assert hour["actual_completeness_status"] == "EXCESS_INTERVALS"
    assert hour["publishable"] is False


def test_duplicate_publication_versions_count_once_in_actual():
    unique = [_interval(1000 + n, n, version="dated", created=datetime(2026, 8, 25, 19, 52)) for n in range(1, 13)]
    pointer = [
        _interval(1000 + n, n, version="pointer", created=datetime(2026, 8, 25, 19, 8)) for n in range(1, 4)
    ]
    history = unique + pointer
    assert len(history) == 15
    hour = aggregate_intervals(history)[0]
    assert hour["actual_interval_count"] == 12
    assert hour["actual_completeness_status"] == "COMPLETE"
    assert hour["publishable"] is True
    assert hour["actual_average_demand_mw"] == sum(1000 + n for n in range(1, 13)) / 12
    assert hour["actual_peak_demand_mw"] == 1012
    assert len(history) == 15


def test_publication_history_is_not_discarded_by_selection():
    history = [_interval(100 + n, n, version="v1") for n in range(1, 13)]
    history.extend(_interval(999, n, version="v0", created=datetime(2026, 8, 25, 18, 0)) for n in range(1, 4))
    hour = aggregate_intervals(history)[0]
    assert hour["actual_completeness_status"] == "COMPLETE"
    assert hour["actual_interval_count"] == 12
    assert {row.source_report_version_id for row in history} == {"v1", "v0"}


def test_classify_dns_and_http_failures():
    assert classify_retrieval_failure(OSError("[Errno 11001] getaddrinfo failed")) == DNS_FAILURE
    response = MagicMock()
    response.status_code = 404
    err = httpx.HTTPStatusError("404", request=MagicMock(), response=response)
    assert classify_retrieval_failure(err) == HTTP_404
    response500 = MagicMock()
    response500.status_code = 502
    err500 = httpx.HTTPStatusError("502", request=MagicMock(), response=response500)
    assert classify_retrieval_failure(err500) == HTTP_5XX


def test_bounded_retry_then_persist():
    sleeps = []
    client = MagicMock()
    client.get.side_effect = [
        MagicMock(status_code=503, content=b"no"),
        MagicMock(status_code=503, content=b"no"),
        MagicMock(status_code=503, content=b"no"),
    ]
    with pytest.raises(Exception) as caught:
        bounded_http_get_bytes(client, "https://example.invalid/file.xml", sleep=sleeps.append)
    assert caught.value.failure_class == HTTP_5XX
    assert client.get.call_count == 3
    assert sleeps == [0.5, 2.0]


def test_http_404_is_not_retried():
    client = MagicMock()
    client.get.return_value = MagicMock(status_code=404, content=b"missing")
    with pytest.raises(Exception) as caught:
        bounded_http_get_bytes(client, "https://example.invalid/missing.xml", sleep=lambda _d: None)
    assert caught.value.failure_class == HTTP_404
    assert client.get.call_count == 1


def test_preflight_dns_failure_is_source_unavailable(monkeypatch):
    monkeypatch.setattr(
        "data_platform.ingestion.retrieval.socket.getaddrinfo",
        MagicMock(side_effect=OSError("[Errno 11001] getaddrinfo failed")),
    )
    result = preflight_ieso_reports()
    assert result["ok"] is False
    assert result["status"] == SOURCE_UNAVAILABLE
    assert result["reason"] == DNS_FAILURE
