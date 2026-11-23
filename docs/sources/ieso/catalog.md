# IESO source catalog

The official IESO Data Directory is catalogued as a first-class Ask Bhalo source inventory.

The Data Directory snapshot used in Increment 02 catalogues **81** unique reports after de-duplication:

| Category | Datasets |
| --- | --- |
| Demand | 9 |
| Supply | 8 |
| Price | 22 |
| System Adequacy | 4 |
| Operating Reserve | 13 |
| Transmission | 21 |
| Archive | 4 |
| **Total** | **81** |

Featured Reports is not a category; a few of these records are also flagged `is_featured`.

## Rule

Catalog first. Ingest selectively.

A catalogued dataset does not imply an ingestion pipeline. Increment 02 expects on the order of 100 catalogued IESO reports, a handful of ingested files, and one commercial data product.

## Canonical categories

Subject domains (not presentation groups):

* Demand
* Supply
* Price
* System Adequacy
* Operating Reserve
* Transmission
* Archive

**Featured Reports** is a presentation grouping. Featured membership is stored as `is_featured` and is not a category.

## Identity

Datasets are identified by the IESO public-report path when available (`ieso:dir:{folder}`), not by tab placement. The same report listed under Demand and Supply is one catalog record.

Related historical series (Hourly Ontario and Market Demand 2002–present; 1994–2002 archive) are separate catalog records.

## Repeatable scan

```powershell
python -m data_platform.cli catalog ieso
python -m data_platform.cli catalog ieso --file tests\fixtures\ieso_data_directory.html
```

Each scan stores a `CatalogScan`, diffs against the previous fingerprint, and never deletes a disappeared dataset. Lifecycle becomes `removed_from_directory`.

## Productization states

`DISCOVERED` → `CATALOGUED` → `PROFILED` → `INGESTION_READY` → `INGESTING` → `RAW_AVAILABLE` → `STANDARDIZED` → `GOVERNED` → `PRODUCTIZED`

Also: `DEPRECATED`, `ARCHIVED`, `FAILED`.

Source lifecycle is not data-product lifecycle.

## Demand family mapped to Ontario Electricity Demand

| Source | Role |
| --- | --- |
| Real-time Totals Report | PRIMARY |
| Hourly Ontario and Market Demand (2002–present) | HISTORICAL |
| Hourly Ontario and Market Demands, 1994–2002 | HISTORICAL |
| Day-ahead Totals Report | SUPPORTING |
| Pre-dispatch Totals Report | SUPPORTING |
| Hourly Electricity Consumption Data | SUPPORTING |
| Industrial Load by Sector Report | SUPPORTING |
| Transmission Tariff Peak System Demand (preliminary / final) | VALIDATION |

Only the historical Demand CSV is ingested in Increment 01/02. The others are catalogued and related, not flattened into the hourly actuals table.
