"""Download current OEB RRR XML samples for schema verification."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

URLS = [
    "https://www.oeb.ca/documents/opendata/rrr/2024-2/ED 2.1.2 Customers & Connections.xml",
    "https://www.oeb.ca/documents/opendata/rrr/2024-2/ED 2.1.5.4 Demand and Revenue.xml",
    "https://www.oeb.ca/documents/opendata/rrr/2024-2/ED 2.1.5.5 Utility Characteristics.xml",
    "https://www.oeb.ca/documents/opendata/rrr/2024-2/ED 2.1.4.2 System Reliability Indicators.xml",
    "https://www.oeb.ca/documents/opendata/rrr/2024-2/ED 2.1.4.1 Service Quality Requirements.xml",
]

OUT = Path("tmp_oeb")


def encoded(url: str) -> str:
    if "://" not in url:
        return quote(url, safe="/")
    scheme, rest = url.split("://", 1)
    host, _, path = rest.partition("/")
    return f"{scheme}://{host}/{quote(path, safe='/')}"


def main() -> None:
    OUT.mkdir(exist_ok=True)
    for index, url in enumerate(URLS, start=1):
        target = OUT / f"s{index}.xml"
        req = Request(encoded(url), headers={"User-Agent": "AskBhalo/1.0 (increment-05 schema check)"})
        try:
            with urlopen(req, timeout=60) as response:
                payload = response.read()
            target.write_bytes(payload)
            print(f"OK {target} {len(payload)} {url}")
        except Exception as exc:
            print(f"FAIL {url} {type(exc).__name__}: {exc}")


if __name__ == "__main__":
    main()
