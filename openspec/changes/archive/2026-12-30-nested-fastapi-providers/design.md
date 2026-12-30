## Context
Synchronous controllers use request-scoped orchestrators and shared application services.

## Decisions
Expose nested dependencies with inspect.Signature. Let FastAPI manage asynchronous providers, caching and finalizers. Continue using local repository bindings in standalone code.

## Risks
Test nested overrides and cleanup on success and exception. Compare OpenAPI with the existing contract.

## Concurrent requests
A warehouse admits at most two requests with disjoint explicit target names. An empty selection runs alone. Only the first entrant can prune. The batch must drain before recycling slots, preventing an unbounded chain of unpruned builds. Even distinct targets may share descendants. Validate against the original base at commit, return a conflict to a stale publisher and let the client retry using its original key. An integration test synchronizes staged sibling builds and checks the pinned reader, retry and replay.

## Coverage
Use coverage.py with subprocess tracing for unittest discovery and the separate recovery stress suite. Measure the full project including scripts and migrations. Ignore tests, the virtual environment and local generated files.
