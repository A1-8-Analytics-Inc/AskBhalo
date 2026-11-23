# OEB catalog methodology

1. Fetch `https://www.oeb.ca/ontarios-energy-sector/open-data`.
2. Parse `.view-open-data .views-row` dynamically.
3. Identity key: `oeb:opendata:<detail-path>`.
4. Fetch each `/open-data/<path>` page.
5. Current files are links in the URL field before the Archive heading.
6. Archive files are `<details>` entries. A later annual or `2024-2` republish is a new artifact, not a duplicate of an older URL.
7. Change types reuse the IESO catalog-change vocabulary, plus file/archive/frequency/format events.
8. Unknown access, licence-per-file, or geometry attributes stay UNKNOWN/NULL.

Do not use a static family list as the discovery implementation. Families such as RRR, rates, GIS, scorecards, and applications are inferred from the titles the inventory actually exposes.
