## Context
The publisher is a trusted coordinator with a fixed source snapshot. Artifact catalog entries can outlive physical tables after maintenance. A contract change may invalidate evidence without invalidating previously pinned reads.

## Decisions
Join verification records with the current database's physical tables. Use the same lookup to decide build reuse and validate publication. Rebuild descendants of repaired or upgraded products through the existing DAG. Use the pinned table's columns when ordering samples. Serialize DuckDB handle creation and teardown within the coordinator, leaving SQL execution concurrent.

## Trade-offs
Catalog checks detect missing tables. The database file and SQL remain trusted. Direct edits to artifact contents are outside the supported workflow.
