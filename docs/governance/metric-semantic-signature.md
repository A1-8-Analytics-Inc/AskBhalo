# Metric semantic signature

A signature is the set of dimensions that prevent false comparison:

- measure, unit
- entity_scope, geographic_scope, temporal_grain
- aggregation_behavior, customer_scope, rate_class_scope
- system_boundary, gross/net, embedded generation
- measurement type, publisher

Example: IESO Ontario Demand is MW at Ontario power-system hourly grain. OEB distributor demand is kW at distributor + generic rate class annual billing grain. Related, not comparable.
