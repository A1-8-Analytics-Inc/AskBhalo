"""IESO public directory listing for Adequacy, FSA, and Industrial Load families.

Filename grammar is taken from the live reports-public.ieso.ca directories.
Totals (DA/PD/RT) keep their own parser in totals_listing.py.
"""

from __future__ import annotations

import re
from datetime import date
from urllib.parse import unquote, urljoin

from data_platform.ingestion.sources.ieso.totals_listing import ListedArtifact

LISTING_HREF = re.compile(r'href=["\']([^"\']+)["\']', re.I)

# Live reports-public.ieso.ca grammar:
# PUB_<Prefix>.xml | _YYYYMMDD.xml | _YYYYMMDD_vN.xml
# Monthly families also use YYYYMM. HTML is used by TTDC peak reports.
FILENAME_RE = re.compile(
    r"^(?P<prefix>PUB_[A-Za-z0-9-]+)"
    r"(?:_(?P<datestamp>\d{6,8}))?"
    r"(?:_v(?P<version>\d+))?"
    r"\.(?P<ext>xml|csv|zip|html)$",
    re.I,
)

PREFIX_FAMILIES = {
    "PUB_Adequacy3": "adequacy",
    "PUB_IndustrLoadBySector": "industrial",
    "PUB_HourlyConsumptionByFSA": "fsa",
    "PUB_TxLimitsAllInService0to34Days": "tx_all_in_service",
    "PUB_TxLimitsOutage0to2Days": "tx_outage_d0_2",
    "PUB_TxLimitsOutage3to34Days": "tx_outage_d3_34",
    "PUB_IntertieScheduleFlow": "intertie_schedule_flow",
    "PUB_RealtimeIntertieSchedLimits": "intertie_limit_rt",
    "PUB_DAIntertieSchedLimits2": "intertie_limit_da",
    "PUB_PredispIntertieSchedLimits": "intertie_limit_pd",
    "PUB_TRAPostauctionMCPLTr1": "tra_lt_r1",
    "PUB_TRAPostauctionMCPLTr2": "tra_lt_r2",
    "PUB_TRAPostauctionMCPSTr1": "tra_st",
    "PUB_TRAPreauctionTTCLT": "tra_ttc_lt",
    "PUB_TRAPreauctionTTCST": "tra_ttc_st",
    "PUB_DAHourlyIntertieLMP": "da_intertie_lmp",
    "PUB_TTDC-PeakSystemDemand-Prelim": "ttdc_prelim",
    "PUB_TTDC-PeakSystemDemand-Final": "ttdc_final",
}


def parse_ieso_report_filename(filename: str) -> ListedArtifact | None:
    name = filename.rsplit("/", 1)[-1]
    match = FILENAME_RE.match(name)
    if match is None:
        return None
    raw_stamp = match.group("datestamp")
    datestamp = None
    if raw_stamp and len(raw_stamp) == 8:
        datestamp = date(int(raw_stamp[0:4]), int(raw_stamp[4:6]), int(raw_stamp[6:8]))
    elif raw_stamp and len(raw_stamp) == 6:
        datestamp = date(int(raw_stamp[0:4]), int(raw_stamp[4:6]), 1)
    version = int(match.group("version")) if match.group("version") else None
    prefix = match.group("prefix")
    ext = match.group("ext").lower()
    is_pointer = raw_stamp is None
    if is_pointer:
        stem = prefix
        kind = "CURRENT_POINTER"
    elif version is None:
        stem = f"{prefix}_{raw_stamp}"
        kind = "DATED_UNVERSIONED"
    else:
        stem = f"{prefix}_{raw_stamp}"
        kind = "DATED_VERSIONED"
    return ListedArtifact(
        filename=name,
        url="",
        prefix=prefix,
        ext=ext,
        datestamp=datestamp,
        hour_ending=None,
        publisher_version=version,
        filename_stem=stem,
        artifact_kind=kind,
        is_current_pointer=is_pointer,
    )


def parse_ieso_report_directory(html: str, base_url: str, *, prefix: str | None = None) -> list[ListedArtifact]:
    seen: dict[str, ListedArtifact] = {}
    for href in LISTING_HREF.findall(html):
        href = unquote(href.split("?")[0])
        name = href.rsplit("/", 1)[-1]
        parsed = parse_ieso_report_filename(name)
        if parsed is None:
            continue
        if prefix and parsed.prefix.lower() != prefix.lower():
            continue
        url = href if href.startswith("http") else urljoin(base_url.rstrip("/") + "/", name)
        seen[name] = ListedArtifact(**{**parsed.__dict__, "url": url})
    items = list(seen.values())
    items.sort(key=lambda item: (item.filename, item.publisher_version or -1))
    return items


def select_artifacts(
    items: list[ListedArtifact],
    *,
    current_only: bool = False,
    extensions: tuple[str, ...] = ("xml",),
) -> list[ListedArtifact]:
    selected = [item for item in items if item.ext in extensions]
    if current_only:
        pointers = [item for item in selected if item.is_current_pointer]
        return pointers or selected[:1]
    return selected
