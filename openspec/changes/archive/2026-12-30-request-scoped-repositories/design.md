## Context

Meridian caches constructor metadata and resolves dependencies using request state. Alpha also serves standalone warehouse clients.

## Goals / Non-Goals

Provide request-local instances without duplicating shared connection owners, admission controls or migrations.

## Decisions

Bind an ASGI request cache and override map via ContextVar across middleware, FastAPI and copied worker contexts. Resolve constructor model dependencies on cache misses. Preserve standalone bindings for command-line use.

## Risks / Trade-offs

Concurrent workers can race on first access. Guard cache access with a per-request reentrant lock. Authentication may resolve identity before actor fields are available.
