# Forecast comparability

Ask Bhalo does not treat Total Load as Ontario Demand.

| Forecast metric | Actual metric | Status | Error publishable? |
| --- | --- | --- | --- |
| ieso_day_ahead_total_load | ontario_electricity_demand | APPROXIMATELY_COMPARABLE | No |
| ieso_predispatch_total_load | ontario_electricity_demand | APPROXIMATELY_COMPARABLE | No |
| ieso_day_ahead_total_load | ieso_realtime_total_load | COMPARABLE_WITH_TRANSFORMATION | No (transform not approved) |
| ieso_realtime_ontario_demand | ontario_electricity_demand | COMPARABLE_WITH_TRANSFORMATION | No (5-min vs hourly; transform not approved) |

Evidence: Real-time Totals publish both ONTARIO DEMAND and Total Load in the same interval with materially different MW.

Alignment still joins on market date + hour ending + EST + geography. Overlay is investigative. Certified error requires EXACTLY_COMPARABLE or an approved transformation.
