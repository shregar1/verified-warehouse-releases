## Why
Middleware ordering and service wiring belong in one factory.

## What Changes
Build an ordered middleware list for FastAPI in MiddlewareFactory.

## Capabilities
### Modified Capabilities
- `warehouse-operations` defines application assembly.

## Impact
Alpha startup only. Preserve HTTP behavior.

The same change covers service injection into middleware, DTOs at each boundary, utility providers and application and HTTP error construction.
