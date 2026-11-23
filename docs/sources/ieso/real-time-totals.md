# IESO Real-time Totals

- Listing: https://reports-public.ieso.ca/public/RealtimeTotals/
- Current: `PUB_RealtimeTotals.xml` (often a partial current hour)
- Dated: `PUB_RealtimeTotals_YYYYMMDDHH.xml`, `_vN` variants
- Retention: rolling ~30 days
- Grain: DeliveryHour × Interval (5-minute). Complete hours are expected to contain up to 12 intervals; the live file may be partial.
- Frequency: after each real-time DSO run (treated as 5-minute)

## Measures

Includes Total Energy/Loss/Load, operating reserve quantities, **ONTARIO DEMAND**, and Flag (e.g. DSO-RD).

ONTARIO DEMAND and Total Load are not the same series. Real-time Totals coexist with Hourly Ontario and Market Demand (`PUB_Demand`); they do not replace it.

Curated asset: `energy_ontario_system_demand_realtime`.
