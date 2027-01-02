# Design

## Context

- `Warehouse.reader()` resolves the release while its group of readers holds `publish_lock`.
- `Warehouse.publish()` is the only runtime code that moves the active pointer, and it holds `publish_lock` for the whole write transaction.
- One process owns the database, so no other process can move the pointer.

## Goals / Non-Goals

**Goals:** remove the per-read lookup without ever handing a new reader a superseded release.

**Non-Goals:** caching authorization or quota checks, changing admission limits, or fixing the drop in successful reads as connections rise. The cache does not fix that drop.

## Decisions

1. **One attribute on `Warehouse`, read and filled only in `reader()`.** Alternative: cache inside `active()`. Rejected, because publication, cleanup and readiness would then trust memory instead of the database.
2. **Clear it in `publish()` as the first step inside `publish_lock`, not after commit.** No reader can refill it until the lock is released, which happens after the commit or rollback. This also covers a failed or uncertain commit: the next reader asks the database.
3. **Do not store an empty release.** A fresh warehouse keeps querying until something is published.
4. **No expiry.** A time limit would add a window for staleness without being needed.

## Risks / Trade-offs

- A future writer of the active pointer that skips `publish()` would leave readers on the old release. A comment at the attribute says so, and a test covers publication.
- A manifest damaged in a running database is no longer noticed by reads until the next publication or restart. Readiness still queries the database and reports it.
- Cleanup cannot drop the cached tables: cleanup keeps the active release, and only publication changes which one is active.
