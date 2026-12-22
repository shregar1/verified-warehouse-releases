## Context
The demo has one trusted publisher coordinating a fixed DuckDB source snapshot.

## Decisions
Return a frozen candidate containing the base ID and a read-only manifest. Publish takes that candidate as a single value and checks its base inside the transaction. Validate scale before opening a database. Keep the existing transaction and lineage checks.

## Trade-offs
Candidate binding prevents accidental relabeling through the supported API. Trusted in-process code still owns the warehouse.
