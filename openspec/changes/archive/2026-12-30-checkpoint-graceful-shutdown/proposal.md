## Why
On Python 3.11 interpreter cleanup can leave the DuckDB write-ahead log after an orderly stop.

## What Changes
Checkpoint at graceful ASGI shutdown, after requests drain.

## Capabilities
### Modified Capabilities
None. The existing release-api server lifecycle requirement already covers this behavior.

## Impact
Server lifespan and shutdown tests.
