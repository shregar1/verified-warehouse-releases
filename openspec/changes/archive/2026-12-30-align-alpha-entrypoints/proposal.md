## Why
Legacy top-level aliases obscure the supported entry points. Operators also need the authenticated role and tenant in every layer's logs.

## What Changes
- **BREAKING** Remove six root import aliases and move demo and document generation to scripts. Replace application.create_app with app.Application.
- Bind tenant and role from the verified Alpha identity.

## Capabilities
### Modified Capabilities
- warehouse-operations

## Impact
Update callers, local operations documentation, tests and service logging. Existing databases and routes stay unchanged.

Document mandatory request boundaries and package conventions. Export nested interfaces, check import order and verify the application entry point.
