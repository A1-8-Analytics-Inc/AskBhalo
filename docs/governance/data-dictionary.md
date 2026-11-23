# Data dictionary

The dictionary records physical source fields (`sem_data_elements`) and a canonical element layer (`sem_canonical_elements`).

## DataElement

A DataElement is a field as published (or as first profiled) on a source dataset. It includes physical type, canonical type, unit, grain, nullability, example, source definition, canonical definition, sensitivity, quality criticality, and key/measure/dimension flags.

Schema evolution increments `schema_version` when the physical type changes. Duplicate `(source_dataset_id, source_field_name)` rows are not created.

## CanonicalDataElement

Publisher-specific names map many-to-one onto canonical elements where the mapping is semantically valid:

* electricity_demand
* market_demand
* electricity_consumption
* forecast_demand
* available_energy
* operating_reserve_requirement
* system_losses
* generator_output
* generator_capability
* energy_price

`Ontario Demand`, `ONTARIO_DEMAND`, and `OntarioDemand` can map to `electricity_demand`. They do not automatically become five glossary terms.

Mappings are versioned (`sem_field_element_maps`).

## Increment 02 coverage

Profiled fields are those on the ingested Hourly Ontario and Market Demand CSV: Date, Hour, Ontario Demand, Market Demand.

Other IESO reports are catalogued without field profiles until they are ingested.

## Operational status fields

Technical dictionary coverage for trust metadata (not IESO source columns):

| Field | Where stored | Meaning |
| --- | --- | --- |
| completeness_state | `src_ingestions`, `dq_completeness_assessments` | COMPLETE / EXPECTED_PARTIAL / SOURCE_LAG / PROCESSING_LAG / MISSING / UNKNOWN |
| quality_origin | ingestions, missing observations, record fates | SOURCE / BHALO / MIXED / UNKNOWN |
| source_health | `src_datasets` | Access and inherited source condition |
| metric_health | `sem_metrics` | Whether the metric is currently trustworthy |
| product_health | `prd_data_products` | Operational trust of the published contract: healthy / degraded / stale / failed / unknown |
| product_maturity | `prd_data_products` | DRAFT / ALPHA / BETA / GA / DEPRECATED |
| product_coverage | `prd_data_products` | MINIMAL / BASELINE / PARTIAL / EXTENDED / TARGET_COMPLETE |
| dependency_lifecycle | `prd_data_product_sources` | PLANNED / ACTIVE / DEPRECATED |
| required_for_current_release | `prd_data_product_sources` | Whether the link may affect current product health |
| relationship_kind | `prd_data_product_sources` | DEPENDENCY / RELATED |
| reconciliation counts | `src_ingestions` | source → parsed → standardized → rejected → published |
