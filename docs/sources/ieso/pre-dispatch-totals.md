# IESO Pre-dispatch Totals

- Listing: https://reports-public.ieso.ca/public/PredispTotals/
- Current: `PUB_PredispTotals.xml`
- Dated: `PUB_PredispTotals_YYYYMMDD.xml`, `PUB_PredispTotals_YYYYMMDD_vN.xml`
- Retention: rolling ~30 days
- Frequency: hourly / after each successful pre-dispatch calculation
- Grain: forecast issue/run × target market hour

Multiple files for the same DeliveryDate are successive forecast runs (and may also be publisher file versions). Ask Bhalo preserves all of them.

Dispatchable load appears as **Total Dispatchable Load Scheduled OFF**, not Day-Ahead's Total Dispatch Load.

There is **no Ontario Demand field**.
