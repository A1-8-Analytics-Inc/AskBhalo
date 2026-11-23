# IESO catalog methodology

## Retrieval

`IESOCatalogDiscoveryAdapter` fetches https://www.ieso.ca/en/Power-Data/Data-Directory (or a local HTML fixture). It does not download report payloads.

## Parse

The Data Directory uses tab panes. Each subject pane has an `h2` category and `.ieso-expand` report blocks.

From each block the adapter captures, when present:

* title
* IESO description
* category
* file formats and current-data links
* report-description URL
* report range / history text
* related historical reports
* current vs archived (Archive tab, plus explicitly labelled historical series)

## Unknown values

If IESO does not publish a field, Ask Bhalo stores `unknown`. Examples:

* Refresh frequency is **not** inferred from “report range: last 30 days” (that is retention).
* Geographic coverage is not assumed to be Ontario unless stated or already governed on an ingested dataset.
* Data grain stays `unknown` until the schema is profiled.

## Deduplication

Identity prefers `reports-public.ieso.ca/public/{Folder}`. Duplicate titles across Featured and a subject tab collapse. Duplicate listings across Demand and Supply become one dataset with a secondary category map.

## Change detection

A content fingerprint is compared on each scan:

| Change | Meaning |
| --- | --- |
| NEW_DATASET | First seen |
| REMOVED_DATASET | Missing from the directory; record retained |
| RENAMED_DATASET | Title changed |
| CATEGORY_CHANGED | Primary subject tab changed |
| FORMAT_CHANGED | Available formats changed |
| SOURCE_URL_CHANGED | Public directory URL changed |
| REPORT_RANGE_CHANGED | Published history window changed |
| DESCRIPTION_CHANGED | IESO prose changed |
| ARCHIVED | Moved to archive / archived status |
| REACTIVATED | Returned to current |
| UNKNOWN_CHANGE | Fingerprint changed without a classified field |

## What this increment does not do

* It does not ingest XML/CSV for catalogued reports other than the existing Demand CSV pipeline.
* It does not scrape authenticated or non-directory IESO pages.
* It does not treat Featured as a domain.
