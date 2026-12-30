## Context
The HTTP layer owns validation, envelope creation and sanitization.
## Goals / Non-Goals
Test each layer directly and preserve the integration tests. Avoid empty DTOs for parameterless operations.
## Decisions
Use named commands, narrow identity fields, secret-safe storage records and typed replay results. Keep domain models for warehouse entities.
## Risks / Trade-offs
Test relocation affects subprocess paths. Check discovery, the complete suite and simulation from the project root.
