"""Download and summarize Track B1 live source files (schema inspection only)."""
from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

import httpx

OUT = Path("tmp_b1")
OUT.mkdir(exist_ok=True)

FILES = {
    "intertie_sf": "https://reports-public.ieso.ca/public/IntertieScheduleFlow/PUB_IntertieScheduleFlow.xml",
    "intertie_sf_year": "https://reports-public.ieso.ca/public/IntertieScheduleFlowYear/PUB_IntertieScheduleFlowYear.xml",
    "rt_isl": "https://reports-public.ieso.ca/public/RealtimeIntertieSchedLimits/PUB_RealtimeIntertieSchedLimits.xml",
    "da_isl": "https://reports-public.ieso.ca/public/DAIntertieSchedLimits2/PUB_DAIntertieSchedLimits2.xml",
    "pd_isl": "https://reports-public.ieso.ca/public/PredispIntertieSchedLimits/PUB_PredispIntertieSchedLimits.xml",
    "tra_lt_r1": "https://reports-public.ieso.ca/public/TRAPostauctionMCPLTr1/PUB_TRAPostauctionMCPLTr1.xml",
    "tra_lt_r2": "https://reports-public.ieso.ca/public/TRAPostauctionMCPLTr2/PUB_TRAPostauctionMCPLTr2.xml",
    "tra_st": "https://reports-public.ieso.ca/public/TRAPostauctionMCPSTr1/PUB_TRAPostauctionMCPSTr1.xml",
    "ttc_lt": "https://reports-public.ieso.ca/public/TRAPreauctionTTCLT/PUB_TRAPreauctionTTCLT.xml",
    "ttc_st": "https://reports-public.ieso.ca/public/TRAPreauctionTTCST/PUB_TRAPreauctionTTCST.xml",
    "da_intertie_lmp": "https://reports-public.ieso.ca/public/DAHourlyIntertieLMP/PUB_DAHourlyIntertieLMP.xml",
    "ttdc_p": "https://reports-public.ieso.ca/public/TTDC-PeakSystemDemand-Prelim/PUB_TTDC-PeakSystemDemand-Prelim.html",
    "ttdc_f": "https://reports-public.ieso.ca/public/TTDC-PeakSystemDemand-Final/PUB_TTDC-PeakSystemDemand-Final.html",
    "tx_help": "https://reports-public.ieso.ca/docrefs/helpfile/TxLimitsAllInService0to34Days_h2.pdf",
    "isf_help": "https://reports-public.ieso.ca/docrefs/helpfile/IntertieScheduleFlow_h2.pdf",
}


def local(tag: str) -> str:
    return tag.split("}", 1)[-1]


def summarize_xml(path: Path) -> dict:
    root = ET.parse(path).getroot()
    tags = {}
    sample_paths = []

    def walk(node, path=""):
        name = local(node.tag)
        here = f"{path}/{name}" if path else name
        tags[name] = tags.get(name, 0) + 1
        if name in {
            "IntertieName", "Intertie", "Name", "Flow", "Schedule", "Import", "Export",
            "Limit", "MCP", "Path", "Rights", "TTC", "EnergyMW", "Interval", "Hour",
            "Auction", "Round", "Injection", "Withdrawal", "Zone",
        } and len(sample_paths) < 40:
            text = (node.text or "").strip()
            if text:
                sample_paths.append((here, text[:80]))
        for child in list(node)[:80]:
            walk(child, here)

    walk(root)
    return {"tags": sorted(tags)[:80], "samples": sample_paths[:25], "bytes": path.stat().st_size}


def main() -> None:
    client = httpx.Client(timeout=90.0, follow_redirects=True, headers={"User-Agent": "AskBhalo/03.4"})
    for key, url in FILES.items():
        ext = url.rsplit(".", 1)[-1]
        dest = OUT / f"{key}.{ext}"
        try:
            response = client.get(url)
            dest.write_bytes(response.content)
            print(f"{key} http={response.status_code} bytes={len(response.content)} -> {dest.name}")
            if ext == "xml" and response.status_code == 200 and len(response.content) > 200:
                summary = summarize_xml(dest)
                print("  tags:", ", ".join(summary["tags"][:40]))
                for path, text in summary["samples"][:12]:
                    print(f"    {path} = {text}")
            elif ext == "html" and response.status_code == 200:
                text = response.text[:1500].replace("\n", " ")
                print("  html:", text[:400])
        except Exception as exc:
            print(f"{key} ERROR {exc}")


if __name__ == "__main__":
    main()
