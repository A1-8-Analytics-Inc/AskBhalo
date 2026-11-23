# IESO Day-Ahead Totals

- Listing: https://reports-public.ieso.ca/public/DATotals/
- Current: `PUB_DATotals.xml`
- Dated: `PUB_DATotals_YYYYMMDD.xml`, `PUB_DATotals_YYYYMMDD_vN.xml`
- Retention: rolling ~30 days (`EPHEMERAL_PUBLIC_SOURCE`)
- Frequency: daily, after the Day-Ahead Market calculation
- Grain: one market hour (DeliveryHour 1–24)
- Authoritative parse format: XML

## Measures (as published)

Total Energy, Total Loss, Total Load, Total Dispatch Load, Total 10S, Total 10N, Total 30R.

There is **no Ontario Demand field**. Ask Bhalo stores Total Load as `ieso_day_ahead_total_load`.

CreatedAt is naive in XML and is interpreted as EST (ADR-005 / ADR-026).
