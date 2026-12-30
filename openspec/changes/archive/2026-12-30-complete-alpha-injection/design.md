## Context
Models and domain repositories already resolve within the active request. Shared services own locks and budgets.

## Goals / Non-Goals
Make each provider replaceable. Keep middleware ordering, safe errors and the HTTP schema. Leave Lattice unchanged.

## Decisions
Use explicit registries and FastAPI dependencies for ordered service inputs. Bind service instances per application and orchestrators per request. Resolve storage adapters separately from domain models. Resolve DTO classes from operation definitions and instantiate fresh responses. Construct exceptions only on failure.

## Risks / Trade-offs
A shared mutable provider could leak caller state. Keep request data out of cached services and verify concurrent overrides. Validate the OpenAPI schema and rejection paths.

## Migration Plan
Update composition, tests and rules together. No persistent data changes are required.
