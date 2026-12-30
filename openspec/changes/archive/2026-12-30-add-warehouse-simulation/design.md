# Design
## Context
Alpha already supplies a FastAPI app factory and a temporary DuckDB test setup.
## Goals / Non-Goals
Replay stateful requests without a running server. Network and process failures remain in the existing suite.
## Decisions
Use TestClient with SF0.01, seed a legacy release, then exercise the current app. Compare artifact IDs against an independent map of expected downstream products. Use a local random generator for target lists. Stop on the first failure because later checks use saved release state.
## Risks / Trade-offs
Product graph changes require updating the expected map. Random release IDs vary across runs, so compare relationships within a run.

## Adversarial runs
Use bounded subprocesses for isolation and timeout handling. Keep the long batch opt-in. Capture suite, stress and individual seed logs in a new ignored directory per run. Hold a completed build before publication with an event so overlap is deterministic.
