# ADR-012 — Relational implementation of the knowledge graph

## Status

Accepted

## Context

The semantic chain (publisher → dataset → field → element → term → metric → product) is a graph. Introducing Neo4j, TigerGraph, GraphQL federation, or a vector database would add operations cost without a demonstrated requirement.

## Decision

Store graph-ready edges in PostgreSQL (`sem_graph_edges`). Expose neighborhood queries over SQL. Visualize in the application from those payloads.

## Consequences

Recursive/neighborhood queries are sufficient for Increment 02. A dedicated graph store can be revisited if query patterns outgrow SQL.
