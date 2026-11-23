# Metric catalog — Ontario Electricity Demand

| Metric | Certification | Grain | Unit | Notes |
| --- | --- | --- | --- | --- |
| Ontario Demand MW | certified | hourly | MW | Source field |
| Market Demand MW | certified | hourly | MW | Source field; includes exports |
| Daily Peak Demand MW | validated | daily | MW | max(hourly Ontario Demand) |
| Daily Minimum Demand MW | validated | daily | MW | |
| Daily Average Demand MW | validated | daily | MW | |
| Daily Load Factor | validated | daily | ratio | avg / peak from actuals |
| Monthly Peak Demand MW | validated | monthly | MW | from hourly actuals, not tariff peaks |
| Monthly Load Factor | validated | monthly | ratio | |
| Annual Peak Demand MW | validated | annual | MW | |
| Demand Growth YoY % | validated | annual | % | average MW change |
| Day-Ahead Forecast Demand MW | draft | hourly | MW | not ingested |
| Pre-Dispatch Forecast Demand MW | draft | hourly | MW | not ingested |
| Day-Ahead Forecast Error MW / % | draft | hourly | MW / % | blocked until forecasts ingested |
| Pre-Dispatch Forecast Error MW / % | draft | hourly | MW / % | blocked until forecasts ingested |
| FSA Electricity Consumption kWh | draft | FSA × hour | kWh | not system demand |
| Industrial Load by Sector | draft | sector × month | as published | approximate NAICS |

Trusted marketing surface: certified + validated only.
