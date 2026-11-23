# Relationship model

Ask Bhalo stores a knowledge graph in PostgreSQL (`sem_graph_edges`). No graph database is required.

## Node types

Publisher, SourceDataset, SourceField, CanonicalDataElement, GlossaryTerm, Metric, DataProduct, Geography, Organization, APIEndpoint, Transformation, QualityRule.

## Edge types

Including: `PUBLISHER_PUBLISHES_DATASET`, `DATASET_HAS_FIELD`, `FIELD_MAPS_TO_ELEMENT`, `ELEMENT_REPRESENTS_TERM`, `TERM_RELATED_TO_TERM`, `DATASET_RELATED_TO_DATASET`, `DATASET_FEEDS_PRODUCT`, `DATASET_SUPPORTS_METRIC`, `FIELD_SUPPORTS_METRIC`, `METRIC_DERIVED_FROM_FIELD`, `METRIC_DERIVED_FROM_METRIC`, `METRIC_RELATED_TO_METRIC`, `PRODUCT_CONTAINS_DATASET`, `PRODUCT_EXPOSES_METRIC`, `PRODUCT_AVAILABLE_THROUGH_API`, `TRANSFORMATION_PRODUCES_METRIC`, `QUALITY_RULE_VALIDATES_FIELD`, `QUALITY_RULE_VALIDATES_METRIC`, `QUALITY_RULE_VALIDATES_DATASET`, `QUALITY_RESULT_AFFECTS_PRODUCT`, `DATASET_HEALTH_AFFECTS_METRIC`, `METRIC_HEALTH_AFFECTS_PRODUCT`, `DATASET_COVERS_GEOGRAPHY`, `METRIC_APPLIES_TO_GEOGRAPHY`.

Demand-family dataset relations:

* Real-time Totals `ACTUAL_COUNTERPART_OF` Day-ahead Totals
* Real-time Totals `ACTUAL_COUNTERPART_OF` Pre-dispatch Totals
* Historical Demand `HISTORICAL_CONTINUATION_OF` Real-time Totals
* FSA Consumption `RELATED_TO` Historical Demand (not equivalent)
* Industrial Load `COMPONENT_CONTEXT_FOR` Historical Demand

Product–source activation (role, dependency lifecycle, required_for_current_release, relationship_kind) lives on `prd_data_product_sources`. RELATED family concepts are not health dependencies of Ontario Electricity Demand.

## API

```text
GET /api/v1/graph
GET /api/v1/graph/neighborhood?entity_type=GlossaryTerm&entity_id=ontario_demand&depth=2
```

UI: Governance → Relationships. The drawing is generated from stored edges.
