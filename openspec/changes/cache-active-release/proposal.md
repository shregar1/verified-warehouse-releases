# Cache the active release for readers

## Why

Every product read queries the database for the active release. In profiling, most busy request threads waited in that lookup. Caching it in a scratch copy raised successful reads by 12 to 30 percent in back-to-back Ubuntu runs (7 percent in one 2,048-connection pair) and cut CPU per successful read by about 40 percent.

## What Changes

- Readers reuse the last release they resolved instead of querying it each time.
- Publication discards the cached release before it writes, under the lock that already excludes readers.
- No new setting, dependency or API change.

## Capabilities

### Modified Capabilities

- `verified-releases`: new readers see the current release after publication, including when the lookup is cached.

## Impact

- `services/warehouse.py` and its tests.
- Only reader pinning uses the cache. Publication, cleanup, refresh planning, export and readiness still query the database.
