"""Bounded retrieval, failure classification, and IESO host preflight."""

from __future__ import annotations

import socket
import time
from typing import Callable

import httpx

from data_platform.exceptions import SourceUnavailableError

DNS_FAILURE = "DNS_FAILURE"
CONNECTION_TIMEOUT = "CONNECTION_TIMEOUT"
HTTP_404 = "HTTP_404"
HTTP_429 = "HTTP_429"
HTTP_5XX = "HTTP_5XX"
CONTENT_ERROR = "CONTENT_ERROR"
UNKNOWN_RETRIEVAL_FAILURE = "UNKNOWN_RETRIEVAL_FAILURE"
SOURCE_UNAVAILABLE = "SOURCE_UNAVAILABLE"

TRANSIENT_FAILURES = {DNS_FAILURE, CONNECTION_TIMEOUT, HTTP_429, HTTP_5XX, UNKNOWN_RETRIEVAL_FAILURE}
NO_RETRY_FAILURES = {HTTP_404, CONTENT_ERROR}

RETRY_BACKOFF_SECONDS = (0.5, 2.0)
IESO_REPORT_HOST = "reports-public.ieso.ca"
IESO_PREFLIGHT_URL = "https://reports-public.ieso.ca/public/Adequacy3/PUB_Adequacy3.xml"


class RetrievalError(SourceUnavailableError):
    def __init__(self, message: str, failure_class: str):
        super().__init__(message)
        self.failure_class = failure_class


def classify_retrieval_failure(exc: BaseException) -> str:
    if isinstance(exc, RetrievalError):
        return exc.failure_class
    status = getattr(getattr(exc, "response", None), "status_code", None)
    if status == 404:
        return HTTP_404
    if status == 429:
        return HTTP_429
    if isinstance(status, int) and 500 <= status <= 599:
        return HTTP_5XX
    text = f"{type(exc).__name__} {exc}".lower()
    if any(token in text for token in ("getaddrinfo", "nameresolution", "11001", "gaierror", "name or service not known")):
        return DNS_FAILURE
    if "timeout" in text or "timed out" in text:
        return CONNECTION_TIMEOUT
    if isinstance(exc, (httpx.ConnectTimeout, httpx.ReadTimeout, httpx.TimeoutException)):
        return CONNECTION_TIMEOUT
    if isinstance(exc, (httpx.ConnectError, OSError)) and any(
        token in text for token in ("getaddrinfo", "11001", "name resolution")
    ):
        return DNS_FAILURE
    return UNKNOWN_RETRIEVAL_FAILURE


def bounded_http_get_bytes(
    client: httpx.Client,
    url: str,
    *,
    attempts: int = 3,
    backoff: tuple[float, ...] = RETRY_BACKOFF_SECONDS,
    sleep: Callable[[float], None] = time.sleep,
) -> bytes:
    last_exc: BaseException | None = None
    last_class = UNKNOWN_RETRIEVAL_FAILURE
    for attempt in range(attempts):
        try:
            response = client.get(url)
            status = response.status_code
            if status == 404:
                raise RetrievalError(f"HTTP 404 for {url}", HTTP_404)
            if status == 429:
                raise RetrievalError(f"HTTP 429 for {url}", HTTP_429)
            if 500 <= status <= 599:
                raise RetrievalError(f"HTTP {status} for {url}", HTTP_5XX)
            response.raise_for_status()
            if not response.content:
                raise RetrievalError(f"Empty body for {url}", CONTENT_ERROR)
            return response.content
        except RetrievalError as exc:
            last_exc = exc
            last_class = exc.failure_class
            if last_class in NO_RETRY_FAILURES or attempt >= attempts - 1:
                raise
        except Exception as exc:
            last_exc = exc
            last_class = classify_retrieval_failure(exc)
            if last_class in NO_RETRY_FAILURES or attempt >= attempts - 1:
                raise RetrievalError(str(exc), last_class) from exc
        delay = backoff[attempt] if attempt < len(backoff) else backoff[-1]
        sleep(delay)
    raise RetrievalError(str(last_exc) if last_exc else f"Failed to retrieve {url}", last_class)


def preflight_ieso_reports(
    *,
    host: str = IESO_REPORT_HOST,
    known_url: str = IESO_PREFLIGHT_URL,
    client: httpx.Client | None = None,
    timeout: float = 15.0,
) -> dict:
    """Verify DNS, host reachability, and one known file before a mass retry."""
    try:
        socket.getaddrinfo(host, 443)
    except OSError as exc:
        return {
            "ok": False,
            "status": SOURCE_UNAVAILABLE,
            "reason": DNS_FAILURE,
            "detail": str(exc)[:500],
        }
    owns_client = client is None
    http = client or httpx.Client(timeout=httpx.Timeout(timeout, connect=timeout), follow_redirects=True)
    try:
        response = http.get(known_url)
        if response.status_code == 404:
            return {
                "ok": False,
                "status": SOURCE_UNAVAILABLE,
                "reason": HTTP_404,
                "detail": f"HTTP 404 {known_url}",
            }
        if response.status_code == 429:
            return {
                "ok": False,
                "status": SOURCE_UNAVAILABLE,
                "reason": HTTP_429,
                "detail": f"HTTP 429 {known_url}",
            }
        if 500 <= response.status_code <= 599:
            return {
                "ok": False,
                "status": SOURCE_UNAVAILABLE,
                "reason": HTTP_5XX,
                "detail": f"HTTP {response.status_code} {known_url}",
            }
        response.raise_for_status()
        if not response.content:
            return {
                "ok": False,
                "status": SOURCE_UNAVAILABLE,
                "reason": CONTENT_ERROR,
                "detail": "empty preflight body",
            }
        return {"ok": True, "status": "OK", "reason": None, "detail": None, "bytes": len(response.content)}
    except Exception as exc:
        reason = classify_retrieval_failure(exc)
        return {
            "ok": False,
            "status": SOURCE_UNAVAILABLE,
            "reason": reason,
            "detail": str(exc)[:500],
        }
    finally:
        if owns_client:
            http.close()


OEB_HOST = "www.oeb.ca"
OEB_PREFLIGHT_URL = "https://www.oeb.ca/ontarios-energy-sector/open-data"


def preflight_oeb_open_data(*, known_url: str | None = None, timeout: float = 15.0) -> dict:
    """DNS + one GET before a large OEB RRR backfill."""
    return preflight_ieso_reports(host=OEB_HOST, known_url=known_url or OEB_PREFLIGHT_URL, timeout=timeout)
