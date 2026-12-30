## Context
DuckDB requires a single writer. Account state lives in SQLite. The local machine uses launchd.

## Goals / Non-Goals
Provide process recovery and verified local snapshots. Host loss still needs off-site storage and a replacement host.

## Decisions
Run a private application copy outside Documents. Start the server with credentials read from a protected file. A supervisor stops its own child for daily copies, checks both restored databases, and publishes the directory by rename. Keep seven generations. Use bounded restart attempts via launchd and probe through loopback without proxies.

## Risks / Trade-offs
A brief daily maintenance window is preferable to copying live DuckDB files. A user launch agent requires a logged-in Mac. No automatic promotion of a second writer.
