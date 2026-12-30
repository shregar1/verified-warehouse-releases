## Context
FastAPI accepts middleware in inbound order. Individual registration prepends layers.

## Decisions
Return fresh Starlette middleware descriptors from the factory. Resolve each class via MiddlewareDependency and inject application services. Close stores if assembly fails.

## Risks
Reversed order would bypass correlation on rejection. Test middleware order and invalid requests.

## Provider scope
Resolve DTO classes through descriptors in consumers and explicit API declarations during schema assembly. Cache provider references within the request. The logging identity helper bootstraps without tracing its own lookup to avoid recursion. Use fresh application and HTTP exceptions throughout the call chain.
