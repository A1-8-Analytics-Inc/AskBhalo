"""Discover IESO Track B1 directory listings."""
from __future__ import annotations

import re
from urllib.parse import unquote

import httpx

HREF = re.compile(r'href=["\']([^"\']+)["\']', re.I)
FN = re.compile(r"^(PUB_[A-Za-z0-9]+)(?:_(\d{8}))?(?:_v(\d+))?\.(xml|csv|zip)$", re.I)

DIRS = {
    "all_in": "https://reports-public.ieso.ca/public/TxLimitsAllInService0to34Days/",
    "d0_2": "https://reports-public.ieso.ca/public/TxLimitsOutage0to2Days/",
    "d3_34": "https://reports-public.ieso.ca/public/TxLimitsOutage3to34Days/",
    "intertie_sf": "https://reports-public.ieso.ca/public/IntertieScheduleFlow/",
    "intertie_sf_yearly": "https://reports-public.ieso.ca/public/IntertieScheduleFlowYearly/",
    "rt_isl": "https://reports-public.ieso.ca/public/IntertieSchedulingLimits/",
    "da_isl": "https://reports-public.ieso.ca/public/DAIntertieSchedulingLimits/",
    "pd_isl": "https://reports-public.ieso.ca/public/PredispIntertieSchedulingLimits/",
    "tra_lt_r1": "https://reports-public.ieso.ca/public/TRAPostauctionMCPLTr1/",
    "tra_lt_r2": "https://reports-public.ieso.ca/public/TRAPostauctionMCPLTr2/",
    "tra_st": "https://reports-public.ieso.ca/public/TRAPostauctionMCPSTr1/",
    "ttc_lt": "https://reports-public.ieso.ca/public/TRAPreauctionTTCLT/",
    "ttc_st": "https://reports-public.ieso.ca/public/TRAPreauctionTTCST/",
    "ttdc_p": "https://reports-public.ieso.ca/public/TTDC-PeakSystemDemand-Prelim/",
    "ttdc_f": "https://reports-public.ieso.ca/public/TTDC-PeakSystemDemand-Final/",
}


def summarize(url: str) -> dict:
    client = httpx.Client(timeout=60.0, follow_redirects=True, headers={"User-Agent": "AskBhalo/03.4"})
    try:
        response = client.get(url)
        status = response.status_code
        html = response.text
    except Exception as exc:
        return {"url": url, "error": str(exc)[:200]}
    names = []
    for href in HREF.findall(html):
        name = unquote(href.split("?")[0]).rsplit("/", 1)[-1]
        if name.upper().startswith("PUB_"):
            names.append(name)
    dated = []
    versioned = 0
    pointers = []
    unparsed = []
    for name in names:
        match = FN.match(name)
        if match is None:
            unparsed.append(name)
            continue
        if match.group(2) is None:
            pointers.append(name)
        else:
            dated.append(match.group(2))
            if match.group(3):
                versioned += 1
    dated.sort()
    return {
        "url": url,
        "http": status,
        "files": len(names),
        "pointers": pointers[:5],
        "dated": len(dated),
        "versioned": versioned,
        "first": dated[0] if dated else None,
        "last": dated[-1] if dated else None,
        "unparsed": unparsed[:8],
        "sample": names[:6],
    }


if __name__ == "__main__":
    for key, url in DIRS.items():
        print(key, summarize(url))
