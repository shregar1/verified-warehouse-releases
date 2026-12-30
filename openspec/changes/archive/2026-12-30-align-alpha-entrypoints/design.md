## Context
Alpha uses the Lattice application layout and each user is their own tenant.

## Decisions
Keep main.py, app.py and startup.py at the root. Application subclasses FastAPI and owns middleware, routes, error handling and schema setup. Run tools as modules. Read identity fields from the post-authentication DTO at log emission so a stage can span authentication.

## Risks
External Python clients must migrate imports. Callers cannot choose the tenant or role through headers.

Use explicit package interfaces and an AST-based check of import blocks. Keep runtime IDs in DTOs and bind only URNs, verified role and masked client fields in shared logs. See docs/rules.md for the full layer responsibilities.
