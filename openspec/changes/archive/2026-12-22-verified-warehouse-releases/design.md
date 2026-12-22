## Context
The demo uses a fixed TPC-H source snapshot and one process that owns the DuckDB file.

## Goals / Non-Goals
Demonstrate concurrent execution, independent contract checks, and consistent reads under publication races and interrupted builds. Cloud, LLMs, and source refresh are outside this demo.

## Decisions
- Use immutable physical tables with unique IDs. Store artifact lineage and successful verification evidence transactionally with each table.
- Embed product-to-artifact mappings in release manifests. Fence publication against the expected active release and check every direct dependency against the candidate manifest. Check and update inside a transaction, serialized by the coordinator.
- Pin a manifest for the lifetime of a reader session. Retain immutable versions for this demo.
- Schedule ready DAG nodes with a thread pool. Rebuild from the latest manifest following a stale publication.

## Risks / Trade-offs
Full materialization costs storage. Single-process coordination bounds throughput. Contracts cover specified properties and depend on independently maintained reference queries.
