## Context

Alpha runs through both FastAPI and standalone simulations. Warehouse transactions and application budgets have different lifetimes.

## Goals / Non-Goals

Follow Meridian's repository and model dependency chain for every class in models. Keep SQL schema and transaction ownership unchanged.

## Decisions

Resolve dependencies at construction so the same factories work outside HTTP. Use one key per model and repository pair. Keep existing account and security repositories, and split candidate and release operations around the shared catalog. Keep the default product dictionary live for existing contract updates.

## Risks / Trade-offs

Registry drift could leave a new model unreachable. Discover model classes in a regression test and compare both registries.

## API lifecycle

FastAPI resolves the registered service provider and creates a fresh orchestrator per request. The controller adapts HTTP inputs and emits the envelope. Orchestrators coordinate service calls and prepare public data. The warehouse continues to own transactions, pins and worker threads.
