## Why

Startup construction separates model and repository traces from the request that uses them.

## What Changes

Resolve declared model dependencies when a repository is first needed and reuse both within one request.

## Capabilities
### Modified Capabilities
- `warehouse-operations` adds request isolation and trace coverage for repositories.

## Impact

Middleware, factories, service wiring and warehouse access change. Existing API and storage contracts remain intact.
