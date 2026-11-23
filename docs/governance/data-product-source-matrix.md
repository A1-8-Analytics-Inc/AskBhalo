# Data product × source matrix

Roles, dependency lifecycle, and `required_for_current_release` are stored on `prd_data_product_sources` and `prd_coverage_matrix`.

Role vocabulary: `PRIMARY`, `SUPPORTING`, `REFERENCE`, `VALIDATION`, `HISTORICAL`, `OPTIONAL`.  
Lifecycle: `PLANNED`, `ACTIVE`, `DEPRECATED`.  
Relationship kind: `DEPENDENCY`, `RELATED`.

## Ontario Electricity Demand (current BETA)

| Source | Role | Lifecycle | Required now | Kind | Representative metric |
| --- | --- | --- | --- | --- | --- |
| Real-time Totals Report | PRIMARY | PLANNED | no | DEPENDENCY | Ontario Demand MW |
| Hourly Ontario and Market Demand (2002–present) | HISTORICAL | ACTIVE | yes | DEPENDENCY | Ontario Demand MW |
| Hourly Ontario and Market Demands, 1994–2002 | HISTORICAL | PLANNED | no | DEPENDENCY | Ontario Demand MW |
| Day-ahead Totals Report | SUPPORTING | PLANNED | no | DEPENDENCY | Day-Ahead Forecast Demand MW |
| Pre-dispatch Totals Report | SUPPORTING | PLANNED | no | DEPENDENCY | Pre-Dispatch Forecast Demand MW |
| Hourly Electricity Consumption Data | OPTIONAL | PLANNED | no | RELATED | FSA Electricity Consumption kWh |
| Industrial Load by Sector Report | OPTIONAL | PLANNED | no | RELATED | Industrial Load by Sector |
| Transmission Tariff Peak System Demand (final / preliminary) | OPTIONAL | PLANNED | no | RELATED | (future sister product) |

API: `GET /api/v1/data-products/energy.ontario.electricity_demand/coverage`

Product family taxonomy: `GET /api/v1/product-families`

Prioritization scores for the demand family live on `src_prioritization`. Highest refresh frequency is not automatic ingest priority.
