# Alpha engineering rules

These rules apply to new endpoints, changes to existing endpoints and code reviews. A working route that bypasses a boundary still needs correction. See the [annotated repository tree](#repository-structure) for where each responsibility belongs.

## Mandatory request and response flow

```text
Request
  → Application
    → middleware chain, in configured inbound order
      ├→ service → repository → model → database (policy and audit only)
      → controller and request validation
        → orchestrator
          ├→ service A → repository → model → database
          ├→ service B → repository → model → database
          ├→ services → utilities
          └→ utilities
        ← orchestrator result
      ← controller response
    ← middleware chain, in reverse order
  ← Application
Response
```

1. **Application.** Accept the ASGI request and invoke the configured middleware chain. Register the routes, dependencies, error handlers and application lifespan at assembly time. Keep business decisions out of startup.
2. **Middleware.** Establish correlation, verify the signed device credential, enforce transport policy, authenticate protected routes and attach the verified context. Middleware may call an injected service for authentication, throttling or audit. Only that service may reach a repository. Keep endpoint business logic in the normal controller path. Middleware can reject a request before controller dispatch. A rejection must still run applicable response and cleanup logic.
3. **Controller.** Own the endpoint contract. Validate path, query, headers and body using FastAPI and the request DTO. Apply the route's access policy, map validated input into the orchestrator contract and call the orchestrator. Never call a repository or database directly.
4. **Orchestrator.** Coordinate one use case. Select and sequence the required services, combine their results, and use utilities directly when needed. A use case may use one or several services. Keep reusable business rules in services. Never bypass the service layer to access a repository, model or database.
5. **Service.** Implement a cohesive business operation. Enforce business invariants, authorize access to the resource and use injected repositories for persistence. Use utilities for supporting work. Do not call a controller or orchestrator, construct an HTTP response or execute SQL.
6. **Repository.** Own all database operations, including reads, writes, locks, transaction handling, queries and mapping between persistent records and service data. This applies to SQL and NoSQL stores. Use the injected model as the interface to the database. Keep the connection and storage-specific details inside this boundary.
7. **Model.** Define the persistent entity, its storage identity, columns or document fields, relationships, constraints and conversions. Models supply the repository's database contract. A service must never use a model to bypass a repository.
8. **Return path.** Repositories return typed results to services. Services return their results to the orchestrator, which returns a use-case result to the controller. The controller owns the response DTO, envelope, HTTP status and endpoint-specific headers. Map expected errors at this boundary. Never expose credentials, SQL, internal exception text or raw storage objects.
9. **Post-processing.** Return through the middleware chain in reverse order. Apply correlation and security headers, final status, timing, audit and cleanup. Release request-scoped resources on success, rejection, failure and cancellation. The application sends the final response.

**No shortcuts.** An injected dependency changes how a component is obtained. It never grants permission to skip a layer. Utilities must not hide database operations. Keep migrations and administrative commands separate from runtime requests. Do not put normal application queries into migrations.

## Repository structure

The comments identify the owner of each layer. Nested packages follow the same parent-to-child rule.

```text
alpha/
├── main.py                 # Load settings and start the server
├── app.py                  # Build the FastAPI Application and register its lifespan
├── startup.py              # Initialize process logging and startup behavior
├── abstractions/           # Define ILayer and the shared contracts for each layer
├── configurations/         # Load and validate environment and runtime settings
├── constants/              # Name stable keys, codes, limits and policy values
├── middlewares/            # Apply request policy and response post-processing
├── controllers/            # Validate transport input and own the HTTP response
│   └── api/v1/             # Versioned HTTP operations
├── decorators/             # Declare reusable route metadata and policies
├── dependencies/           # Resolve injected collaborators in the correct scope
├── factories/              # Map known keys to implementation classes and instances
├── dtos/                   # Define validated contracts across boundaries
│   └── middleware/request_context/
│       ├── abstraction.py  # Shared correlation fields and validation
│       ├── pre.py          # Verified request context before authentication
│       ├── post.py         # Add trusted identity after authentication
│       └── __init__.py     # Export the public context types
├── orchestrator/           # Coordinate services and utilities for each use case
├── services/               # Implement business rules and resource authorization
├── repositories/           # Execute database operations via models
├── models/                 # Define persistent records, relationships and constraints
├── utilities/              # Provide reusable helpers without business-flow decisions
├── exceptions/             # Separate domain failures from HTTP error mapping
├── migrations/             # Upgrade existing schemas and data safely
├── design-note.pdf         # Explain release publication and verification
├── OPERATIONS.md           # Maintain the local warehouse and its supervisor
├── SECURITY-REVIEW.md      # Record the security review and regression checks
├── scripts/                # Run operational tools, simulations and checks
├── tests/                  # Mirror source packages and exercise their contracts
├── openspec/               # Record requirements, scenarios and change history
├── docs/                   # Explain design rules and procedures
├── Makefile                # Provide repeatable local commands
├── pyproject.toml          # Declare Python requirements and project configuration
└── uv.lock                 # Pin the resolved dependency set
```

## Package structure and inheritance

- Keep only `app.py`, `main.py` and `startup.py` as Python files in the repository root. Import `Application` from `app`. Put executable tools in `scripts/` and run them as modules. Remove superseded imports and update packaging, tests, documentation and operational commands together.
- Every Python package and subpackage, including test packages, must have `abstraction.py` and `__init__.py`. The shared root is `abstractions/abstraction.py`. Non-code directories such as assets, data, configuration documents and build artifacts do not become Python packages.
- Put the shared `<Name>Layer` in `abstractions/<name>.py`. Factory, service, exception, dependency, decorator, model, repository, configuration, middleware and constant layers inherit `ILayer`. Use singular names, including `ExceptionLayer` and `DependencyLayer`.
- Define the top-level interface in the matching package's `abstraction.py`. A nested interface inherits its immediate parent's interface. A concrete component inherits the most specific local interface. Preserve framework base classes and generic types where required.
- Expose the local interface with an explicit import and `__all__` in each package's `__init__.py`. Export intentionally public implementations there when needed. Keep initialization free of client construction, network calls and database work. Use a lazy export only to break an import cycle or defer an optional dependency.
- Test the complete chain. Checking only that the leaf inherits `ILayer` misses skipped intermediate interfaces.

```text
ILayer → FactoryLayer → IFactory → ModelFactory
ILayer → ModelLayer → IModel → Record
ILayer → ControllerLayer → IController → IAPIController → IV1Controller → RefreshController
ILayer → OrchestratorLayer → IOrchestrator → IAPIOrchestrator → IV1Orchestrator → RefreshOrchestrator
```

## Module-level docstrings in `__init__.py`

Every `__init__.py` must start with a package docstring before any imports. Use this template in place of the file-level template.

```python
"""Module description.

Longer description of what this module does and how to use it.

File:
    __init__.py: Exposes the package's public functions.
    addition.py: Defines the add function.

Example:
    >>> from arithmetic import add
    >>> add(1, 2)
    3
"""
```

- **File** lists each Python file directly in the package, including `__init__.py`, with a short description of its responsibility. Nested packages document their own files.
- **Example** demonstrates the package's public interface using its actual import path and expected output. Write `None.` if the package exposes no usable example.
- Replace placeholder descriptions and names. Update the file list and example when the package changes.

## File-level docstrings

Every Python file except `__init__.py` must begin with a module docstring as its first statement, before any imports. Start with a one-sentence description, then explain what the module does and how to use it. Keep the following section names and order.

```python
"""Add two integers.

Use my_function for a single calculation or Adder for repeated calls.
Omit the second argument to use DEFAULT_INCREMENT.

Class:
    Adder: Adds an increment to an integer.

Method:
    my_function(value, increment) (int): Return the sum of the two integers.

Var:
    DEFAULT_INCREMENT (int): Increment used when the caller omits it.

Example:
    >>> from mymodule import my_function
    >>> my_function(1, 2)
    3
"""
```

- **Class** lists public classes and their responsibilities.
- **Method** lists public module-level functions with their signatures, return types and purpose. Document methods belonging to a class in that class's docstring.
- **Var** lists public module-level variables and constants with their types and meanings.
- **Example** shows a minimal import and use of the module in Python doctest format with expected output.
- Use the actual module path and public names. Write `None.` under any section that does not apply. Update the docstring whenever the module's public interface changes.

## Class-level docstrings

Every Python class must have a docstring as its first statement. Start with a one-sentence summary. Add a longer paragraph only when it helps explain the class's purpose, constraints or behavior. Keep the following sections in order.

```python
class MyClass:
    """Short description.

    Longer description if needed.

    Attributes:
        attr1 (int): First value supplied at construction.
        attr2 (int): Second value supplied at construction.

    Methods:
        total() (int): Return the sum of both values.

    Example:
        >>> obj = MyClass(1, 2)
        >>> obj.attr1
        1
        >>> obj.total()
        3
    """
```

- **Attributes** lists public attributes with their types and meanings.
- **Methods** lists public methods with their signatures, return types in parentheses and a short description of each operation. Omit `self` and `cls` from signatures.
- **Example** shows a minimal, reproducible use of the class with expected output in Python doctest format.
- Write `None.` under a section that does not apply. Replace placeholders and keep the docstring aligned with the public interface.

## Function and method docstrings

Use the following template for functions and methods, including `__init__`. Document constructor parameters on `__init__`. Its return type is `None`.

```python
def example(param1, param2):
    """Short description.

    Args:
        param1 (type): Description of param1.
        param2 (type): Description of param2.

    Returns:
        type: Description of return value.

    Raises:
        ExceptionType: When this can happen.
    """
```

- **Args** lists parameter names, types and purposes, including injected dependencies. Omit `self` and `cls`.
- **Returns** describes the return type and value.
- **Raises** lists each expected exception and its trigger.
- Write `None.` under a section that does not apply.

## Docstring validation

Run `make check-docstrings` from the repository root. The same check runs in `make check`. It reads tracked and new Python sources, including tests, and reports locations for malformed sections, stale package file lists, missing public classes or methods, and mismatched argument names.

The [documentation DTOs](../dtos/docstrings/) use the existing DTO dependency and factory. Resolve the appropriate schema and call `from_docstring` with the raw or cleaned Python docstring. A section containing `None.` becomes an empty mapping for inventories or `None` for an absent example or return value.

| Source | DTO | Ordered headings |
|---|---|---|
| Package initializer | `ModuleDocstringDTO` | File, Example |
| Other Python file | `FileDocstringDTO` | Class, Method, Var, Example |
| Class | `ClassDocstringDTO` | Attributes, Methods, Example |
| Function or method | `MethodDocstringDTO` | Args, Returns, Raises |

Review the meaning of descriptions and run relevant examples separately. The static checker does not execute examples or infer the complete set of exceptions raised by other layers.

## Python import order

Use three groups separated by exactly one blank line. Omit empty groups. Sort module paths lexicographically within each group, and sort imported names lexicographically within a statement. Keep aliases attached to their original names.

1. Put all direct `import` statements first, regardless of origin. Follow them with standard-library `from … import …` statements in the same group.
2. Put `from … import …` statements for installed third-party libraries in the second group.
3. Put project and relative `from … import …` statements in the last group.

```python
import base64
import json
from pathlib import Path
from uuid import UUID

from fastapi import FastAPI, Request
from pydantic import BaseModel, Field

from app import Application
from models.abstraction import IModel
```

Keep a module docstring first and any required `__future__` imports immediately after it. Preserve scope when sorting imports inside functions, type-checking guards and optional dependency blocks. Do not move a guarded import across executable code. Run `make sort-imports` to fix the order and `make check-imports` to verify it without editing files.

## Injection, storage and DTOs

### Required dependency and factory chain

Each consumer declares the collaborator it needs. The dependency resolves it through the corresponding factory. Keep registration keys in application code, reject unknown keys and keep the complete wiring visible to tests. Never select an implementation from untrusted request data.

| Consumer | Dependency | Factory | What the consumer receives |
|---|---|---|---|
| Repository | [ModelDependency](../dependencies/model.py) | [ModelFactory](../factories/model.py) | The model class for its domain key |
| Service | [RepositoryDependency](../dependencies/repository.py) | [RepositoryFactory](../factories/repository.py) | A repository with its model supplied, or a binding that resolves it on first use |
| Orchestrator | [ServiceDependency](../dependencies/services.py) | [ServiceFactory](../factories/services.py) | One or more services in constructor order |
| Controller | [OrchestratorDependency](../dependencies/orchestrator.py) | [OrchestratorFactory](../factories/orchestrator.py) | A fresh orchestrator for the declared operation |
| Application | [MiddlewareDependency](../dependencies/middleware.py) | [MiddlewareFactory](../factories/middleware.py) | The ordered stack of middleware descriptors |
| Any exception consumer | [ExceptionDependency](../dependencies/exception.py) | [ExceptionFactory](../factories/exception.py) | A fresh application or HTTP exception |
| Any DTO consumer | [DTODependency](../dependencies/dto.py) | [DTOFactory](../factories/dto.py) | The registered DTO class for a layer or response envelope |
| Any utility consumer | [UtilityDependency](../dependencies/utility.py) | [UtilityFactory](../factories/utility.py) | A registered utility function or class |

- Give each persistent domain model a dedicated repository and matching registry keys. Declare the model with `Depends(ModelDependency(...))` on the repository constructor. Register database connections, pinned readers and security stores separately as storage resources. Do not manufacture domain models for them.
- Inject a repository binding into a long-lived service when its repository depends on the caller. Resolve it within the active request. Standalone tools may reuse a local instance. Never carry a request-scoped repository into a different request.
- Declare an orchestrator and its service dependencies together in `OrchestratorFactory.registry`. For example, a use case needing both release and account operations would declare `(ExampleOrchestrator, releases, accounts)` and accept those two services in that order. FastAPI must be able to override either dependency independently. Keep shared locks, quotas and admission budgets on the application services.
- Test provider overrides, unknown keys, service order, request isolation and error mapping when changing wiring. Verify a successful request and a rejected request, including their correlation fields.

### Scope and storage

- Share configuration, connection pools and safe application resources through lifespan hooks. Scope caller-specific state to one request. Resolve caller-dependent model and repository bindings in the request scope. Never store caller identity on a shared instance.
- Keep DTOs specific to their boundary. Validate request data before orchestration and map service results into public response types. Use explicit conversions when a boundary changes ownership or meaning. Do not expose password hashes, bearer credentials, signing material or internal record data in responses.
- Keep persistent identity separate from request correlation. Use UUID URNs for record identity, preserve creation timestamps, update modification timestamps, and support deletion and metadata according to the schema. Apply migrations to existing data and test both new and upgraded stores.
- Enforce tenant scope and ownership for reads and writes. Keep atomic changes together. If a write fails, roll back or leave a recoverable state. Release owned resources in a context manager or `finally`. Translate exceptions only at a boundary that can add context or recover.

### Middleware, DTOs, utilities and exceptions

- The application obtains its ordered middleware stack from `MiddlewareFactory`. Resolve each middleware through `MiddlewareDependency` and the factory registry. Keep registration order and constructor wiring together in the factory. Establish request context before access checks and unwind the stack in reverse order on success and rejection.
- Inject every service used by middleware through `ServiceDependency`, which resolves it through `ServiceFactory`. Apply the same rule to each service used by an orchestrator. Middleware may reach repositories only through services. Never instantiate a service inside middleware or pass it a repository.
- Every layer that constructs a DTO must obtain its type through `DTODependency` and `DTOFactory`. This includes middleware contexts, API declarations, request schemas, controller inputs, orchestrator results, service commands, repository records and response envelopes. Keep request types visible to FastAPI and validate bodies before dispatch. Pass existing typed values through unchanged where appropriate. Cache type resolution only. Create a fresh DTO for each payload.
- Orchestrators, services, middleware, repositories, controllers and other utilities may consume utilities. Resolve each through `UtilityDependency` and `UtilityFactory`. Keep dependency graphs acyclic. Do not use utilities to bypass authorization, service orchestration or repository boundaries. Share budgets within the owning application. Keep caller-specific state within its request.
- Obtain a fresh application or HTTP exception from `ExceptionFactory` through the exception dependency wherever a layer raises one. Raise the returned exception at the failure site. Services, repositories, orchestrators and utilities raise application errors. Controllers translate these into safe HTTP errors. Middleware may reject a request directly at the transport boundary. Preserve retry headers and chain the original cause unless suppressing sensitive details. Never reuse exception instances or expose raw exception messages.
- Test the effective middleware order, service identity, DTO and utility overrides, exception translation and cleanup on rejected requests. Verify factory and dependency events under the request URN. Stack construction and application resource setup belong to startup.

## Request context and logging

- Require exactly one valid `X-Reference-ID` and one verified `X-Device-Fingerprint` for HTTP requests. Verify the versioned HMAC credential in request-context middleware before dispatch. Reject missing, duplicate, malformed or forged credentials. A signed device credential proves issuance only. User authentication and authorization remain required.
- Use only the standard optional `Idempotency-Key` header for retries. Do not treat `X-Idempotency-Key` as an alias. Scope replay records to the caller, operation and intended request. An identical retry must not repeat a completed write. Reject a key reused with a conflicting payload and prevent concurrent duplicates.
- Build a validated pre-authentication DTO with the request and reference identifiers, masked fingerprint and optional masked retry key. Build the post-authentication DTO from the same verified fields and trusted identity. Never accept an identity or tenant override from arbitrary headers.
- Keep `request_id`, `reference_id`, `user_id`, `user_type_id` and other internal IDs where required for application logic and compatibility. Never bind fields ending in `_id` to logs. Keep the HTTP response headers `X-Transaction-ID`, `X-Transaction-URN`, `X-Reference-ID` and `X-Reference-URN`. Preserve the transaction URN through one attempt and create a new one for a retry.
- Bind `urn`, `reference_urn`, `idempotency_key`, `device_fingerprint`, `user_urn`, `user_type_code` and `tenant_urn` centrally. Use a dash for unavailable log values. Use keyed digests for the retry key and fingerprint. Never log their raw values, signing secrets, authorization headers, passwords or full request bodies.
- Emit a start and a completion event for each major operation, including factories and dependencies. Record the layer, operation, parent, outcome and elapsed time. Preserve correlation through worker threads and asynchronous calls. Reset context when the request ends. Bind authenticated values at emission time so stages that span authentication log the correct final identity.

## Alpha-specific rules

- Set `tenant_urn` to the authenticated `user_urn`. Take `user_type_code` from the validated account role. Leave unavailable fields unset for anonymous and service identities. Never invent a tenant.
- Keep `ALPHA_DEVICE_HMAC_KEY` private to trusted provisioning and the server. The local Swagger proxy supplies an issued credential. Clients cannot send a logged digest as a replacement.
- For `POST /refresh`, scope idempotency to the authenticated operator and requested product set. Replay a matching success for 24 hours without rebuilding, pruning or publishing again. A deliberate new refresh needs a new key.
- Rebuild only the requested products and their dependents. Reuse unaffected artifacts, validate candidates and publish atomically. Reject stale candidates. A failed build must leave the previous release readable.
- Preserve all ten operations, the local DuckDB and account database formats, and graceful shutdown. Run the demo using `python -m scripts.demo`. The adversarial target runs unit tests, recovery stress and 100 seeded simulations with 102 checks per seed.

## Verification and review

- Update the active OpenSpec change and affected requirement scenarios for multi-file changes. Keep documentation, package exports, commands and tests synchronized.
- Preserve FastAPI's nested dependency graph, request cache, override identity and cleanup on both success and failure. Keep long-lived warehouse locks shared across requests.
- Run `make coverage` locally. Require at least 90% statement coverage across application code, migrations and scripts.
- Mirror the source package layout under `tests/`. Use one test class per class-based test file. Cover success, validation failures, authentication, authorization, dependency overrides, tenant isolation, error translation, cleanup and concurrent requests.
- Validate package inheritance and exports, import order and schema compatibility. Check actual log bindings as well as rendered output. Exercise invalid signatures, missing headers, safe replay and conflicting retries.
- Run `make check-imports` and `make adversarial` locally. Record the result and investigate failures. Use temporary stores and test credentials. Keep live data and credentials out of source control.

## API definitions and decorators

- Declare each business operation once as an `APIDTO` under `constants/api/definition/`. Name it on `APIDefinition`. Declare the method, path, operation ID, request and response types, success status, caller policy and agent policy together. Keep public access explicit.
- Apply exactly one `@api(APIDefinition.OPERATION)` to the controller's `handle` method. Put `@timer("controller")` immediately below `@api(...)` so timing covers handler success and failure exactly once. Preserve the function signature and async behavior with `functools.wraps`. Put operation dependencies on the decorator. Derive registration, OpenAPI and access checks from the same definition. Do not hard-code a parallel route list in middleware or redeclare a business route with a framework decorator.
- Validate the enabled collection with `APIDefinitionDTO` at startup. Reject duplicate operation IDs or method and path pairs. Check that registered handlers match enabled declarations. Test missing and duplicate definitions, access denial and OpenAPI compatibility when changing a route.
- Keep decorators in `decorators/` and export the public decorator there. A decorator attaches metadata or handles shared instrumentation. It must never query storage, decide business outcomes or construct a response envelope.

## MCP and agent access

- Treat user permissions and agent grants as separate requirements. `AccessDTO` defines read, write and delete capabilities. `AgentAccessDTO` selects an operation's action and blocked agents. An absent action, unsupported action, blocked identity or missing capability denies tool access. Never expose login as a tool.
- Generate tools only from enabled definitions with a supported input schema. Apply the agent's allowed tags, capabilities and user permissions when listing tools and again on invocation. Reject unknown tools, undeclared parameters and paths outside the declared operation. Restrict tool counts and validate arguments before dispatch.
- Forward calls through the authenticated API. Verify the MCP and agent credentials and bind the agent to the authenticated identity. Never accept an agent name as proof of identity. Preserve request context, tenant isolation, audit and replay protection. Never pass credentials to a model or write them to logs.
- Alpha currently exposes no MCP tools. All ten API definitions disable agent access. Reject agent credentials until a verified agent integration is configured and tested.

## Boundary checks

[Warehouse services](../services/warehouse.py) coordinate builds. [Warehouse repositories](../repositories/warehouse/) execute product SQL and own transactions. [Verification](../services/verification.py) evaluates the returned measurements. The [boundary tests](../tests/abstractions/test_request_boundaries.py) check for direct database calls and reversed dependencies.

## File reference

Expand a section for file-level responsibilities. Paths are relative to the repository root. The index excludes ignored and generated local files.

<details>
<summary>Root files (12)</summary>

```text
.gitattributes  # Version-control file handling
.gitignore  # Exclude generated output and local secrets
Makefile  # Reproducible commands for development and verification
OPERATIONS.md  # Local service operation, upgrades and recovery
README.md  # Setup, API examples and local verification
SECURITY-REVIEW.md  # Security boundaries and regression coverage
app.py  # Construct the FastAPI application, routes, handlers and middleware
design-note.pdf  # Warehouse release design and verification example
main.py  # Start the ASGI service with runtime configuration
pyproject.toml  # Python dependencies and project settings
startup.py  # Configure logging and startup behavior
uv.lock  # Exact dependency versions

```

</details>

<details>
<summary>.github (2)</summary>

```text
.github/workflows/adversarial.yml  # Automate adversarial
.github/workflows/test.yml  # Automate test

```

</details>

<details>
<summary>abstractions (19)</summary>

```text
abstractions/__init__.py  # Export ILayer and shared layer types
abstractions/abstraction.py  # Provide shared layer context and URN-based logging
abstractions/configuration.py  # Implement ConfigurationLayer
abstractions/constant.py  # Implement ConstantLayer, ConstantEnumType
abstractions/controller.py  # Implement ControllerLayer
abstractions/decorator.py  # Implement DecoratorLayer
abstractions/dependency.py  # Implement DependencyLayer, RequestDependencies
abstractions/dto.py  # Implement DTOLayer
abstractions/exception.py  # Implement ExceptionLayer
abstractions/factory.py  # Implement FactoryLayer
abstractions/middleware.py  # Implement MiddlewareLayer
abstractions/migration.py  # Implement MigrationLayer
abstractions/model.py  # Implement ModelLayer
abstractions/orchestrator.py  # Implement OrchestratorLayer
abstractions/repository.py  # Implement RepositoryLayer
abstractions/script.py  # Implement ScriptLayer
abstractions/service.py  # Implement ServiceLayer
abstractions/test.py  # Implement TestLayer
abstractions/utility.py  # Implement UtilityLayer

```

</details>

<details>
<summary>configurations (6)</summary>

```text
configurations/__init__.py  # Export IConfiguration
configurations/abstraction.py  # Define IConfiguration from ConfigurationLayer
configurations/auth.py  # Provide service_tokens
configurations/runtime.py  # Provide settings
configurations/security.py  # Configure SecurityPolicy
configurations/transport.py  # Provide tls_options, local_tls

```

</details>

<details>
<summary>constants (13)</summary>

```text
constants/__init__.py  # Export IConstant
constants/abstraction.py  # Define IConstant from ConstantLayer
constants/api/__init__.py  # Export IAPIConstant
constants/api/abstraction.py  # Define IAPIConstant from IConstant
constants/api/definition/__init__.py  # Export IDefinitionAPIConstant
constants/api/definition/abstraction.py  # Define IDefinitionAPIConstant from IAPIConstant
constants/api/role.py  # Declare Role
constants/model.py  # Declare Model
constants/request_headers.py  # Provide parse_headers, verified_headers, correlation_headers and others
constants/warehouse/__init__.py  # Export IWarehouseConstant
constants/warehouse/abstraction.py  # Define IWarehouseConstant from IConstant
constants/warehouse/definitions.py  # Define DEFINITIONS
constants/warehouse/product.py  # Define PRODUCTS

```

</details>

<details>
<summary>controllers (9)</summary>

```text
controllers/__init__.py  # Export IController
controllers/abstraction.py  # Define IController from ControllerLayer
controllers/api/__init__.py  # Export IAPIController
controllers/api/abstraction.py  # Define IAPIController from IController
controllers/api/v1/__init__.py  # Export IV1Controller
controllers/api/v1/abstraction.py  # Define IV1Controller from IAPIController
controllers/api/v1/accounts.py  # Implement CreateController, RemoveController, LoginController and others
controllers/api/v1/releases.py  # Implement HealthController, ReleaseFetchController, ProductsController and others
controllers/responses.py  # Provide success, failure

```

</details>

<details>
<summary>decorators (5)</summary>

```text
decorators/__init__.py  # Export IDecorator
decorators/abstraction.py  # Define IDecorator from DecoratorLayer
decorators/access.py  # Implement RoutePolicy
decorators/api.py  # Implement APIDecorator
decorators/timer.py  # Implement TimerDecorator

```

</details>

<details>
<summary>dependencies (10)</summary>

```text
dependencies/__init__.py  # Export IDependency
dependencies/abstraction.py  # Define IDependency from DependencyLayer
dependencies/dto.py  # Resolve DTODependency
dependencies/exception.py  # Resolve ExceptionDependency
dependencies/middleware.py  # Resolve MiddlewareDependency
dependencies/model.py  # Resolve ModelDependency
dependencies/orchestrator.py  # Resolve OrchestratorDependency
dependencies/repository.py  # Resolve RepositoryDependency, RepositoryBinding
dependencies/services.py  # Resolve ServiceDependency
dependencies/utility.py  # Resolve UtilityDependency

```

</details>

<details>
<summary>docs (5)</summary>

```text
docs/alpha-api-canvas-dark.png  # Alpha api canvas dark configuration
docs/alpha-api-canvas.png  # Alpha api canvas configuration
docs/alpha-db-canvas-dark.png  # Alpha db canvas dark configuration
docs/alpha-db-canvas.png  # Alpha db canvas configuration
docs/rules.md  # Architecture, coding rules and package map

```

</details>

<details>
<summary>dtos (39)</summary>

```text
dtos/__init__.py  # Export IDTO
dtos/abstraction.py  # Define IDTO from DTOLayer
dtos/docstrings/__init__.py  # Export the four documentation DTOs and shared parser
dtos/docstrings/abstraction.py  # Parse section headings and validate common documentation fields
dtos/docstrings/class_level.py  # Describe public attributes and methods
dtos/docstrings/file.py  # Validate module classes, functions, variables and examples
dtos/docstrings/method.py  # Validate function parameters, returns and exceptions
dtos/docstrings/module.py  # Validate the files and example for a package initializer
dtos/middleware/__init__.py  # Export IMiddlewareDTO
dtos/middleware/abstraction.py  # Define IMiddlewareDTO from IDTO
dtos/middleware/access.py  # Validate AccessDTO
dtos/middleware/agent.py  # Validate AgentAccessDTO
dtos/middleware/api.py  # Validate APIDTO
dtos/middleware/api_definition.py  # Validate APIDefinitionDTO
dtos/middleware/request_context/__init__.py  # Export RequestContext, PreRequestContext, PostRequestContext
dtos/middleware/request_context/abstraction.py  # Define RequestContext from IMiddlewareDTO
dtos/middleware/request_context/abstrction.py  # Expose the request context under its alternate spelling
dtos/middleware/request_context/post.py  # Validate PostRequestContext
dtos/middleware/request_context/pre.py  # Validate PreRequestContext
dtos/orchestrator/__init__.py  # Export IOrchestratorDTO
dtos/orchestrator/abstraction.py  # Define IOrchestratorDTO from IDTO
dtos/orchestrator/accounts.py  # Validate LoginInput, CreateInput, RemoveInput and others
dtos/orchestrator/releases.py  # Validate ProductInput, RefreshInput, RefreshResult
dtos/repository/__init__.py  # Export IRepositoryDTO
dtos/repository/abstraction.py  # Define IRepositoryDTO from IDTO
dtos/repository/accounts.py  # Validate InsertUser, PasswordRecord, InsertSession and others
dtos/repository/releases.py  # Validate ReplayKey, StoredReplay
dtos/request/__init__.py  # Export IRequestDTO
dtos/request/abstraction.py  # Define IRequestDTO from IDTO
dtos/request/accounts.py  # Validate Credentials, NewUser
dtos/request/refresh.py  # Validate Refresh
dtos/response/__init__.py  # Export IResponseDTO
dtos/response/abstraction.py  # Define IResponseDTO from IDTO
dtos/response/envelope.py  # Validate Envelope
dtos/response/payloads.py  # Validate Health, Release, Definition and others
dtos/service/__init__.py  # Export IServiceDTO
dtos/service/abstraction.py  # Define IServiceDTO from IDTO
dtos/service/accounts.py  # Validate Authenticate, Register, DeleteAccount and others
dtos/service/releases.py  # Validate ProductQuery, RefreshCommand, RefreshClaim
```

</details>

<details>
<summary>exceptions (8)</summary>

```text
exceptions/__init__.py  # Export IException
exceptions/abstraction.py  # Define IException from ExceptionLayer
exceptions/app/__init__.py  # Export IAppException
exceptions/app/abstraction.py  # Define IAppException from IException
exceptions/app/warehouse.py  # Define ContractError, PublicationError, StaleRelease
exceptions/http/__init__.py  # Export IHTTPException
exceptions/http/abstraction.py  # Define IHTTPException from IException
exceptions/warehouse.py  # Provide warehouse definitions

```

</details>

<details>
<summary>factories (10)</summary>

```text
factories/__init__.py  # Export IFactory
factories/abstraction.py  # Define IFactory from FactoryLayer
factories/dto.py  # Construct DTOFactory
factories/exception.py  # Construct ExceptionFactory
factories/middleware.py  # Construct MiddlewareFactory
factories/model.py  # Construct ModelFactory
factories/orchestrator.py  # Construct OrchestratorFactory
factories/repository.py  # Construct RepositoryFactory
factories/services.py  # Construct ServiceFactory
factories/utility.py  # Construct UtilityFactory

```

</details>

<details>
<summary>middlewares (7)</summary>

```text
middlewares/__init__.py  # Export IMiddleware
middlewares/abstraction.py  # Define IMiddleware from MiddlewareLayer
middlewares/access.py  # Implement Access
middlewares/request/__init__.py  # Export IRequestMiddleware
middlewares/request/abstraction.py  # Define IRequestMiddleware from IMiddleware
middlewares/request/context.py  # Implement RequestContextMiddleware
middlewares/security.py  # Provide security_headers, validate_transport

```

</details>

<details>
<summary>migrations (7)</summary>

```text
migrations/__init__.py  # Export IMigration
migrations/abstraction.py  # Define IMigration from MigrationLayer
migrations/accounts.py  # Provide migrate
migrations/audit.sql  # Define or migrate audit
migrations/blocklist.py  # Provide migrate
migrations/records.py  # Provide initialize_catalog, migrate
migrations/warehouse.py  # Provide initialize

```

</details>

<details>
<summary>models (6)</summary>

```text
models/__init__.py  # Export IModel
models/abstraction.py  # Define IModel from ModelLayer
models/identity.py  # Model Identity
models/product.py  # Model Product
models/record.py  # Model Record
models/release.py  # Model Release, Candidate

```

</details>

<details>
<summary>openspec (145)</summary>

```text
openspec/changes/archive/.gitkeep  # Keep the directory in version control
openspec/changes/archive/2026-12-22-verified-warehouse-releases/.openspec.yaml  # Change metadata
openspec/changes/archive/2026-12-22-verified-warehouse-releases/design.md  # Implementation decisions
openspec/changes/archive/2026-12-22-verified-warehouse-releases/proposal.md  # Scope and motivation
openspec/changes/archive/2026-12-22-verified-warehouse-releases/specs/verified-releases/spec.md  # Requirements and testable scenarios
openspec/changes/archive/2026-12-22-verified-warehouse-releases/tasks.md  # Implementation checklist
openspec/changes/archive/2026-12-23-harden-release-boundaries/.openspec.yaml  # Change metadata
openspec/changes/archive/2026-12-23-harden-release-boundaries/design.md  # Implementation decisions
openspec/changes/archive/2026-12-23-harden-release-boundaries/proposal.md  # Scope and motivation
openspec/changes/archive/2026-12-23-harden-release-boundaries/specs/verified-releases/spec.md  # Requirements and testable scenarios
openspec/changes/archive/2026-12-23-harden-release-boundaries/tasks.md  # Implementation checklist
openspec/changes/archive/2026-12-23-verify-artifact-lifecycle/.openspec.yaml  # Change metadata
openspec/changes/archive/2026-12-23-verify-artifact-lifecycle/design.md  # Implementation decisions
openspec/changes/archive/2026-12-23-verify-artifact-lifecycle/proposal.md  # Scope and motivation
openspec/changes/archive/2026-12-23-verify-artifact-lifecycle/specs/verified-releases/spec.md  # Requirements and testable scenarios
openspec/changes/archive/2026-12-23-verify-artifact-lifecycle/tasks.md  # Implementation checklist
openspec/changes/archive/2026-12-30-add-warehouse-simulation/.openspec.yaml  # Change metadata
openspec/changes/archive/2026-12-30-add-warehouse-simulation/design.md  # Implementation decisions
openspec/changes/archive/2026-12-30-add-warehouse-simulation/proposal.md  # Scope and motivation
openspec/changes/archive/2026-12-30-add-warehouse-simulation/specs/warehouse-simulation/spec.md  # Requirements and testable scenarios
openspec/changes/archive/2026-12-30-add-warehouse-simulation/tasks.md  # Implementation checklist
openspec/changes/archive/2026-12-30-align-alpha-entrypoints/.openspec.yaml  # Change metadata
openspec/changes/archive/2026-12-30-align-alpha-entrypoints/design.md  # Implementation decisions
openspec/changes/archive/2026-12-30-align-alpha-entrypoints/proposal.md  # Scope and motivation
openspec/changes/archive/2026-12-30-align-alpha-entrypoints/specs/warehouse-operations/spec.md  # Requirements and testable scenarios
openspec/changes/archive/2026-12-30-align-alpha-entrypoints/tasks.md  # Implementation checklist
openspec/changes/archive/2026-12-30-assemble-middleware-stack/.openspec.yaml  # Change metadata
openspec/changes/archive/2026-12-30-assemble-middleware-stack/design.md  # Implementation decisions
openspec/changes/archive/2026-12-30-assemble-middleware-stack/proposal.md  # Scope and motivation
openspec/changes/archive/2026-12-30-assemble-middleware-stack/specs/warehouse-operations/spec.md  # Requirements and testable scenarios
openspec/changes/archive/2026-12-30-assemble-middleware-stack/tasks.md  # Implementation checklist
openspec/changes/archive/2026-12-30-checkpoint-graceful-shutdown/.openspec.yaml  # Change metadata
openspec/changes/archive/2026-12-30-checkpoint-graceful-shutdown/design.md  # Implementation decisions
openspec/changes/archive/2026-12-30-checkpoint-graceful-shutdown/proposal.md  # Scope and motivation
openspec/changes/archive/2026-12-30-checkpoint-graceful-shutdown/tasks.md  # Implementation checklist
openspec/changes/archive/2026-12-30-common-record-fields/.openspec.yaml  # Change metadata
openspec/changes/archive/2026-12-30-common-record-fields/design.md  # Implementation decisions
openspec/changes/archive/2026-12-30-common-record-fields/proposal.md  # Scope and motivation
openspec/changes/archive/2026-12-30-common-record-fields/specs/release-api/spec.md  # Requirements and testable scenarios
openspec/changes/archive/2026-12-30-common-record-fields/specs/warehouse-access/spec.md  # Requirements and testable scenarios
openspec/changes/archive/2026-12-30-common-record-fields/tasks.md  # Implementation checklist
openspec/changes/archive/2026-12-30-complete-alpha-injection/.openspec.yaml  # Change metadata
openspec/changes/archive/2026-12-30-complete-alpha-injection/design.md  # Implementation decisions
openspec/changes/archive/2026-12-30-complete-alpha-injection/proposal.md  # Scope and motivation
openspec/changes/archive/2026-12-30-complete-alpha-injection/specs/warehouse-operations/spec.md  # Requirements and testable scenarios
openspec/changes/archive/2026-12-30-complete-alpha-injection/tasks.md  # Implementation checklist
openspec/changes/archive/2026-12-30-document-python-interfaces/.openspec.yaml  # Change metadata
openspec/changes/archive/2026-12-30-document-python-interfaces/design.md  # Implementation decisions
openspec/changes/archive/2026-12-30-document-python-interfaces/proposal.md  # Scope and motivation
openspec/changes/archive/2026-12-30-document-python-interfaces/specs/python-documentation/spec.md  # Requirements and testable scenarios
openspec/changes/archive/2026-12-30-document-python-interfaces/tasks.md  # Implementation checklist
openspec/changes/archive/2026-12-30-durable-mutation-replay/.openspec.yaml  # Change metadata
openspec/changes/archive/2026-12-30-durable-mutation-replay/design.md  # Implementation decisions
openspec/changes/archive/2026-12-30-durable-mutation-replay/proposal.md  # Scope and motivation
openspec/changes/archive/2026-12-30-durable-mutation-replay/specs/warehouse-operations/spec.md  # Requirements and testable scenarios
openspec/changes/archive/2026-12-30-durable-mutation-replay/tasks.md  # Implementation checklist
openspec/changes/archive/2026-12-30-enforce-lattice-origin-policy/.openspec.yaml  # Change metadata
openspec/changes/archive/2026-12-30-enforce-lattice-origin-policy/design.md  # Implementation decisions
openspec/changes/archive/2026-12-30-enforce-lattice-origin-policy/proposal.md  # Scope and motivation
openspec/changes/archive/2026-12-30-enforce-lattice-origin-policy/specs/warehouse-access/spec.md  # Requirements and testable scenarios
openspec/changes/archive/2026-12-30-enforce-lattice-origin-policy/tasks.md  # Implementation checklist
openspec/changes/archive/2026-12-30-enforce-request-boundaries/.openspec.yaml  # Change metadata
openspec/changes/archive/2026-12-30-enforce-request-boundaries/design.md  # Implementation decisions
openspec/changes/archive/2026-12-30-enforce-request-boundaries/proposal.md  # Scope and motivation
openspec/changes/archive/2026-12-30-enforce-request-boundaries/specs/warehouse-operations/spec.md  # Requirements and testable scenarios
openspec/changes/archive/2026-12-30-enforce-request-boundaries/tasks.md  # Implementation checklist
openspec/changes/archive/2026-12-30-extend-lattice-security/.openspec.yaml  # Change metadata
openspec/changes/archive/2026-12-30-extend-lattice-security/design.md  # Implementation decisions
openspec/changes/archive/2026-12-30-extend-lattice-security/proposal.md  # Scope and motivation
openspec/changes/archive/2026-12-30-extend-lattice-security/specs/warehouse-access/spec.md  # Requirements and testable scenarios
openspec/changes/archive/2026-12-30-extend-lattice-security/tasks.md  # Implementation checklist
openspec/changes/archive/2026-12-30-inject-model-repositories/.openspec.yaml  # Change metadata
openspec/changes/archive/2026-12-30-inject-model-repositories/design.md  # Implementation decisions
openspec/changes/archive/2026-12-30-inject-model-repositories/proposal.md  # Scope and motivation
openspec/changes/archive/2026-12-30-inject-model-repositories/specs/warehouse-operations/spec.md  # Requirements and testable scenarios
openspec/changes/archive/2026-12-30-inject-model-repositories/tasks.md  # Implementation checklist
openspec/changes/archive/2026-12-30-layer-contract-tests/.openspec.yaml  # Change metadata
openspec/changes/archive/2026-12-30-layer-contract-tests/design.md  # Implementation decisions
openspec/changes/archive/2026-12-30-layer-contract-tests/proposal.md  # Scope and motivation
openspec/changes/archive/2026-12-30-layer-contract-tests/specs/release-api/spec.md  # Requirements and testable scenarios
openspec/changes/archive/2026-12-30-layer-contract-tests/tasks.md  # Implementation checklist
openspec/changes/archive/2026-12-30-migrate-lattice-pi-layout/.openspec.yaml  # Change metadata
openspec/changes/archive/2026-12-30-migrate-lattice-pi-layout/design.md  # Implementation decisions
openspec/changes/archive/2026-12-30-migrate-lattice-pi-layout/proposal.md  # Scope and motivation
openspec/changes/archive/2026-12-30-migrate-lattice-pi-layout/specs/warehouse-operations/spec.md  # Requirements and testable scenarios
openspec/changes/archive/2026-12-30-migrate-lattice-pi-layout/tasks.md  # Implementation checklist
openspec/changes/archive/2026-12-30-nested-fastapi-providers/.openspec.yaml  # Change metadata
openspec/changes/archive/2026-12-30-nested-fastapi-providers/design.md  # Implementation decisions
openspec/changes/archive/2026-12-30-nested-fastapi-providers/proposal.md  # Scope and motivation
openspec/changes/archive/2026-12-30-nested-fastapi-providers/specs/warehouse-operations/spec.md  # Requirements and testable scenarios
openspec/changes/archive/2026-12-30-nested-fastapi-providers/tasks.md  # Implementation checklist
openspec/changes/archive/2026-12-30-operate-secure-warehouse/.openspec.yaml  # Change metadata
openspec/changes/archive/2026-12-30-operate-secure-warehouse/design.md  # Implementation decisions
openspec/changes/archive/2026-12-30-operate-secure-warehouse/proposal.md  # Scope and motivation
openspec/changes/archive/2026-12-30-operate-secure-warehouse/specs/warehouse-operations/spec.md  # Requirements and testable scenarios
openspec/changes/archive/2026-12-30-operate-secure-warehouse/tasks.md  # Implementation checklist
openspec/changes/archive/2026-12-30-production-safeguards/.openspec.yaml  # Change metadata
openspec/changes/archive/2026-12-30-production-safeguards/design.md  # Implementation decisions
openspec/changes/archive/2026-12-30-production-safeguards/proposal.md  # Scope and motivation
openspec/changes/archive/2026-12-30-production-safeguards/specs/warehouse-operations/spec.md  # Requirements and testable scenarios
openspec/changes/archive/2026-12-30-production-safeguards/tasks.md  # Implementation checklist
openspec/changes/archive/2026-12-30-protect-warehouse-api/.openspec.yaml  # Change metadata
openspec/changes/archive/2026-12-30-protect-warehouse-api/design.md  # Implementation decisions
openspec/changes/archive/2026-12-30-protect-warehouse-api/proposal.md  # Scope and motivation
openspec/changes/archive/2026-12-30-protect-warehouse-api/specs/warehouse-access/spec.md  # Requirements and testable scenarios
openspec/changes/archive/2026-12-30-protect-warehouse-api/tasks.md  # Implementation checklist
openspec/changes/archive/2026-12-30-request-scoped-repositories/.openspec.yaml  # Change metadata
openspec/changes/archive/2026-12-30-request-scoped-repositories/design.md  # Implementation decisions
openspec/changes/archive/2026-12-30-request-scoped-repositories/proposal.md  # Scope and motivation
openspec/changes/archive/2026-12-30-request-scoped-repositories/specs/warehouse-operations/spec.md  # Requirements and testable scenarios
openspec/changes/archive/2026-12-30-request-scoped-repositories/tasks.md  # Implementation checklist
openspec/changes/archive/2026-12-30-require-reference-id/.openspec.yaml  # Change metadata
openspec/changes/archive/2026-12-30-require-reference-id/design.md  # Implementation decisions
openspec/changes/archive/2026-12-30-require-reference-id/proposal.md  # Scope and motivation
openspec/changes/archive/2026-12-30-require-reference-id/specs/warehouse-operations/spec.md  # Requirements and testable scenarios
openspec/changes/archive/2026-12-30-require-reference-id/tasks.md  # Implementation checklist
openspec/changes/archive/2026-12-30-run-coordinator-in-production/.openspec.yaml  # Change metadata
openspec/changes/archive/2026-12-30-run-coordinator-in-production/design.md  # Implementation decisions
openspec/changes/archive/2026-12-30-run-coordinator-in-production/proposal.md  # Scope and motivation
openspec/changes/archive/2026-12-30-run-coordinator-in-production/specs/release-api/spec.md  # Requirements and testable scenarios
openspec/changes/archive/2026-12-30-run-coordinator-in-production/specs/verified-releases/spec.md  # Requirements and testable scenarios
openspec/changes/archive/2026-12-30-run-coordinator-in-production/tasks.md  # Implementation checklist
openspec/changes/archive/2026-12-30-signed-request-context/.openspec.yaml  # Change metadata
openspec/changes/archive/2026-12-30-signed-request-context/design.md  # Implementation decisions
openspec/changes/archive/2026-12-30-signed-request-context/proposal.md  # Scope and motivation
openspec/changes/archive/2026-12-30-signed-request-context/specs/release-api/spec.md  # Requirements and testable scenarios
openspec/changes/archive/2026-12-30-signed-request-context/tasks.md  # Implementation checklist
openspec/changes/archive/2026-12-30-trace-local-refresh/.openspec.yaml  # Change metadata
openspec/changes/archive/2026-12-30-trace-local-refresh/design.md  # Implementation decisions
openspec/changes/archive/2026-12-30-trace-local-refresh/proposal.md  # Scope and motivation
openspec/changes/archive/2026-12-30-trace-local-refresh/specs/warehouse-operations/spec.md  # Requirements and testable scenarios
openspec/changes/archive/2026-12-30-trace-local-refresh/tasks.md  # Implementation checklist
openspec/changes/archive/2026-12-30-verify-reused-backups/.openspec.yaml  # Change metadata
openspec/changes/archive/2026-12-30-verify-reused-backups/design.md  # Implementation decisions
openspec/changes/archive/2026-12-30-verify-reused-backups/proposal.md  # Scope and motivation
openspec/changes/archive/2026-12-30-verify-reused-backups/specs/warehouse-operations/spec.md  # Requirements and testable scenarios
openspec/changes/archive/2026-12-30-verify-reused-backups/tasks.md  # Implementation checklist
openspec/config.yaml  # Specification workflow settings
openspec/specs/.gitkeep  # Keep the directory in version control
openspec/specs/python-documentation/spec.md  # Define the Python documentation and validation requirements
openspec/specs/release-api/spec.md  # Requirements and testable scenarios
openspec/specs/verified-releases/spec.md  # Requirements and testable scenarios
openspec/specs/warehouse-access/spec.md  # Requirements and testable scenarios
openspec/specs/warehouse-operations/spec.md  # Requirements and testable scenarios
openspec/specs/warehouse-simulation/spec.md  # Requirements and testable scenarios
```

</details>

<details>
<summary>orchestrator (8)</summary>

```text
orchestrator/__init__.py  # Export IOrchestrator
orchestrator/abstraction.py  # Define IOrchestrator from OrchestratorLayer[Service]
orchestrator/api/__init__.py  # Export IAPIOrchestrator
orchestrator/api/abstraction.py  # Define IAPIOrchestrator from IOrchestrator[Service]
orchestrator/api/v1/__init__.py  # Export IV1Orchestrator
orchestrator/api/v1/abstraction.py  # Define IV1Orchestrator from IAPIOrchestrator[Service]
orchestrator/api/v1/accounts.py  # Implement CreateOrchestrator, RemoveOrchestrator, LoginOrchestrator and others
orchestrator/api/v1/releases.py  # Implement HealthOrchestrator, ReleaseOrchestrator, ProductsOrchestrator and others

```

</details>

<details>
<summary>repositories (12)</summary>

```text
repositories/__init__.py  # Export IRepository
repositories/abstraction.py  # Define IRepository from RepositoryLayer
repositories/accounts.py  # Implement AccountRepository
repositories/record.py  # Implement RecordRepository
repositories/security.py  # Implement SecurityStores
repositories/warehouse/__init__.py  # Export IWarehouseRepository
repositories/warehouse/abstraction.py  # Define IWarehouseRepository from IRepository
repositories/warehouse/catalog.py  # Implement CandidateRepository, ReleaseRepository
repositories/warehouse/database.py  # Implement WarehouseDatabase
repositories/warehouse/product.py  # Implement ProductRepository
repositories/warehouse/reader.py  # Implement Reader
repositories/warehouse/recovery.py  # Provide verify, copy_accounts

```

</details>

<details>
<summary>scripts (14)</summary>

```text
scripts/__init__.py  # Export IScript
scripts/abstraction.py  # Define IScript from ScriptLayer
scripts/adversarial.py  # Provide execute, simulate, batch and others
scripts/check_docstrings.py  # Check source inventories and all four documentation formats
scripts/check_imports.py  # Check or fix import order within each Python scope
scripts/client.py  # Implement ReferenceClient
scripts/demo.py  # Demonstrate safe publication and stale candidate rejection
scripts/design_note.py  # Generate the warehouse design note
scripts/launch_agent.py  # Provide install
scripts/operate.py  # Provide backup, probe, supervise
scripts/simulation.py  # Implement SimulationRunner
scripts/stress.py  # Implement RecoveryStress
scripts/swagger.py  # Provide forward, create_ui
scripts/watchdog.py  # Implement NoRedirect
```

</details>

<details>
<summary>services (8)</summary>

```text
services/__init__.py  # Export IService
services/abstraction.py  # Define IService from ServiceLayer
services/accounts.py  # Implement Accounts
services/credentials.py  # Implement CredentialsPolicy
services/releases.py  # Implement ReleaseService
services/security.py  # Implement SecurityService
services/verification.py  # Provide verify, has_current_evidence
services/warehouse.py  # Implement Warehouse

```

</details>

<details>
<summary>tests (157)</summary>

```text
tests/__init__.py  # Export ITest
tests/abstraction.py  # Define ITest from TestLayer
tests/abstractions/__init__.py  # Export ILayer and shared layer types
tests/abstractions/abstraction.py  # Define IAbstractionTest from ITest
tests/abstractions/test_layer_inheritance.py  # Test layer inheritance
tests/abstractions/test_request_boundaries.py  # Test request boundaries
tests/abstractions/test_request_dependencies.py  # Test request dependencies
tests/configurations/__init__.py  # Export IConfigurationTest
tests/configurations/abstraction.py  # Define IConfigurationTest from ITest
tests/configurations/test_origin_policy.py  # Test origin policy
tests/constants/__init__.py  # Export IConstantTest
tests/constants/abstraction.py  # Define IConstantTest from ITest
tests/constants/api/__init__.py  # Export IAPIConstantTest
tests/constants/api/abstraction.py  # Define IAPIConstantTest from IConstantTest
tests/constants/api/definition/__init__.py  # Export IDefinitionAPIConstantTest
tests/constants/api/definition/abstraction.py  # Define IDefinitionAPIConstantTest from IAPIConstantTest
tests/constants/api/definition/test_api_definition.py  # Test api definition
tests/constants/test_request_headers.py  # Test request headers
tests/constants/warehouse/__init__.py  # Export IWarehouseConstantTest
tests/constants/warehouse/abstraction.py  # Define IWarehouseConstantTest from IConstantTest
tests/constants/warehouse/test_definitions.py  # Test definitions
tests/controllers/__init__.py  # Export IControllerTest
tests/controllers/abstraction.py  # Define IControllerTest from ITest
tests/controllers/api/__init__.py  # Export IAPIControllerTest
tests/controllers/api/abstraction.py  # Define IAPIControllerTest from IControllerTest
tests/controllers/api/v1/__init__.py  # Export IV1ControllerTest
tests/controllers/api/v1/abstraction.py  # Define IV1ControllerTest from IAPIControllerTest
tests/controllers/api/v1/test_create_controller.py  # Test create controller
tests/controllers/api/v1/test_health_controller.py  # Test health controller
tests/controllers/api/v1/test_identity_controller.py  # Test identity controller
tests/controllers/api/v1/test_login_controller.py  # Test login controller
tests/controllers/api/v1/test_logout_controller.py  # Test logout controller
tests/controllers/api/v1/test_product_controller.py  # Test product controller
tests/controllers/api/v1/test_products_controller.py  # Test products controller
tests/controllers/api/v1/test_refresh_controller.py  # Test refresh controller
tests/controllers/api/v1/test_release_fetch_controller.py  # Test release fetch controller
tests/controllers/api/v1/test_remove_controller.py  # Test remove controller
tests/controllers/api/v1/test_server.py  # Test server
tests/controllers/test_migration.py  # Test migration
tests/decorators/__init__.py  # Export IDecoratorTest
tests/decorators/abstraction.py  # Define IDecoratorTest from ITest
tests/decorators/test_route_policy.py  # Test route policy
tests/dependencies/__init__.py  # Export IDependencyTest
tests/dependencies/abstraction.py  # Define IDependencyTest from ITest
tests/dependencies/test_injection.py  # Test injection
tests/dependencies/test_layer_providers.py  # Test layer providers
tests/dependencies/test_nested_fastapi.py  # Test nested fastapi
tests/dependencies/test_repository_dependencies.py  # Test repository dependencies
tests/dtos/__init__.py  # Export IDTOTest
tests/dtos/abstraction.py  # Define IDTOTest from ITest
tests/dtos/docstrings/__init__.py  # Export the documentation test interface
tests/dtos/docstrings/abstraction.py  # Inherit the shared DTO test interface
tests/dtos/docstrings/test_class.py  # Test class docstring validation and provider resolution
tests/dtos/docstrings/test_file.py  # Test file docstring validation and provider resolution
tests/dtos/docstrings/test_method.py  # Test method docstring validation and provider resolution
tests/dtos/docstrings/test_module.py  # Test module docstring validation and provider resolution
tests/dtos/middleware/__init__.py  # Export IMiddlewareDTOTest
tests/dtos/middleware/abstraction.py  # Define IMiddlewareDTOTest from IDTOTest
tests/dtos/middleware/request_context/__init__.py  # Export RequestContext, PreRequestContext, PostRequestContext
tests/dtos/middleware/request_context/abstraction.py  # Define IRequestContextMiddlewareDTOTest from IMiddlewareDTOTest
tests/dtos/middleware/request_context/test_pre_context.py  # Test pre context
tests/dtos/orchestrator/__init__.py  # Export IOrchestratorDTOTest
tests/dtos/orchestrator/abstraction.py  # Define IOrchestratorDTOTest from IDTOTest
tests/dtos/orchestrator/test_logout_input.py  # Test logout input
tests/dtos/repository/__init__.py  # Export IRepositoryDTOTest
tests/dtos/repository/abstraction.py  # Define IRepositoryDTOTest from IDTOTest
tests/dtos/repository/test_insert_user.py  # Test insert user
tests/dtos/request/__init__.py  # Export IRequestDTOTest
tests/dtos/request/abstraction.py  # Define IRequestDTOTest from IDTOTest
tests/dtos/request/test_credentials.py  # Test credentials
tests/dtos/request/test_refresh.py  # Test refresh
tests/dtos/response/__init__.py  # Export IResponseDTOTest
tests/dtos/response/abstraction.py  # Define IResponseDTOTest from IDTOTest
tests/dtos/response/test_envelope.py  # Test envelope
tests/dtos/service/__init__.py  # Export IServiceDTOTest
tests/dtos/service/abstraction.py  # Define IServiceDTOTest from IDTOTest
tests/dtos/service/test_issued_token.py  # Test issued token
tests/exceptions/__init__.py  # Export IExceptionTest
tests/exceptions/abstraction.py  # Define IExceptionTest from ITest
tests/exceptions/app/__init__.py  # Export IAppExceptionTest
tests/exceptions/app/abstraction.py  # Define IAppExceptionTest from IExceptionTest
tests/exceptions/app/test_application_error.py  # Test application error
tests/exceptions/http/__init__.py  # Export IHTTPExceptionTest
tests/exceptions/http/abstraction.py  # Define IHTTPExceptionTest from IExceptionTest
tests/exceptions/http/test_controller_error.py  # Test controller error
tests/factories/__init__.py  # Export IFactoryTest
tests/factories/abstraction.py  # Define IFactoryTest from ITest
tests/factories/test_model_factory.py  # Test model factory
tests/factories/test_orchestration.py  # Test orchestration
tests/factories/test_repository_factory.py  # Test repository factory
tests/middlewares/__init__.py  # Export IMiddlewareTest
tests/middlewares/abstraction.py  # Define IMiddlewareTest from ITest
tests/middlewares/request/__init__.py  # Export IRequestMiddlewareTest
tests/middlewares/request/abstraction.py  # Define IRequestMiddlewareTest from IMiddlewareTest
tests/middlewares/request/test_request_context.py  # Test request context
tests/middlewares/request/test_signed_context.py  # Test signed context
tests/middlewares/test_access.py  # Test access
tests/migrations/__init__.py  # Export IMigrationTest
tests/migrations/abstraction.py  # Define IMigrationTest from ITest
tests/migrations/test_blocklist.py  # Test blocklist
tests/migrations/test_records.py  # Test records
tests/models/__init__.py  # Export IModelTest
tests/models/abstraction.py  # Define IModelTest from ITest
tests/models/test_product.py  # Test product
tests/models/test_record.py  # Test record
tests/orchestrator/__init__.py  # Export IOrchestratorTest
tests/orchestrator/abstraction.py  # Define IOrchestratorTest from ITest
tests/orchestrator/api/__init__.py  # Export IAPIOrchestratorTest
tests/orchestrator/api/abstraction.py  # Define IAPIOrchestratorTest from IOrchestratorTest
tests/orchestrator/api/v1/__init__.py  # Export IV1OrchestratorTest
tests/orchestrator/api/v1/abstraction.py  # Define IV1OrchestratorTest from IAPIOrchestratorTest
tests/orchestrator/api/v1/test_create_orchestrator.py  # Test create orchestrator
tests/orchestrator/api/v1/test_health_orchestrator.py  # Test health orchestrator
tests/orchestrator/api/v1/test_identity_orchestrator.py  # Test identity orchestrator
tests/orchestrator/api/v1/test_login_orchestrator.py  # Test login orchestrator
tests/orchestrator/api/v1/test_logout_orchestrator.py  # Test logout orchestrator
tests/orchestrator/api/v1/test_product_orchestrator.py  # Test product orchestrator
tests/orchestrator/api/v1/test_products_orchestrator.py  # Test products orchestrator
tests/orchestrator/api/v1/test_refresh_orchestrator.py  # Test refresh orchestrator
tests/orchestrator/api/v1/test_release_orchestrator.py  # Test release orchestrator
tests/orchestrator/api/v1/test_remove_orchestrator.py  # Test remove orchestrator
tests/repositories/__init__.py  # Export IRepositoryTest
tests/repositories/abstraction.py  # Define IRepositoryTest from ITest
tests/repositories/test_account_repository.py  # Test account repository
tests/repositories/warehouse/__init__.py  # Export IWarehouseRepositoryTest
tests/repositories/warehouse/abstraction.py  # Define IWarehouseRepositoryTest from IRepositoryTest
tests/repositories/warehouse/test_release_repository.py  # Test release repository
tests/repositories/warehouse/test_transaction.py  # Test transaction
tests/scripts/__init__.py  # Export IScriptTest
tests/scripts/abstraction.py  # Define IScriptTest from ITest
tests/scripts/test_adversarial.py  # Test adversarial
tests/scripts/test_check_docstrings.py  # Test missing files, methods, classes and stale argument lists
tests/scripts/test_demo.py  # Test demo
tests/scripts/test_import_order.py  # Test import order
tests/scripts/test_launch_agent.py  # Test launch agent
tests/scripts/test_operations.py  # Test operations
tests/scripts/test_probe.py  # Test probe
tests/scripts/test_simulation.py  # Test simulation
tests/scripts/test_swagger.py  # Test swagger
tests/scripts/test_watchdog.py  # Test watchdog
tests/services/__init__.py  # Export IServiceTest
tests/services/abstraction.py  # Define IServiceTest from ITest
tests/services/test_accounts.py  # Test accounts
tests/services/test_extended_security.py  # Test extended security
tests/services/test_release_service.py  # Test release service
tests/services/test_replay.py  # Test replay
tests/services/test_warehouse.py  # Test warehouse
tests/utilities/__init__.py  # Export IUtilityTest
tests/utilities/abstraction.py  # Define IUtilityTest from ITest
tests/utilities/database/__init__.py  # Export IDatabaseUtilityTest
tests/utilities/database/abstraction.py  # Define IDatabaseUtilityTest from IUtilityTest
tests/utilities/test_device_hmac.py  # Test device hmac
tests/utilities/test_privacy.py  # Test privacy
tests/utilities/test_tracing.py  # Test tracing
tests/utilities/warehouse/__init__.py  # Export IWarehouseUtilityTest
tests/utilities/warehouse/abstraction.py  # Define IWarehouseUtilityTest from IUtilityTest
tests/utilities/warehouse/test_dependency_levels.py  # Test dependency levels
```

</details>

<details>
<summary>utilities (13)</summary>

```text
utilities/__init__.py  # Export IUtility
utilities/abstraction.py  # Define IUtility from UtilityLayer
utilities/budget.py  # Implement Budget, PrincipalBudget
utilities/database/__init__.py  # Export IDatabaseUtility
utilities/database/abstraction.py  # Define IDatabaseUtility from IUtility
utilities/hmac.py  # Implement DeviceHMAC
utilities/log_identity.py  # Provide log_identity
utilities/operational_logs.py  # Provide private_log
utilities/privacy.py  # Provide sanitize
utilities/tracing.py  # Implement RequestFilter
utilities/warehouse/__init__.py  # Export IWarehouseUtility
utilities/warehouse/abstraction.py  # Define IWarehouseUtility from IUtility
utilities/warehouse/plan.py  # Provide dependency_levels

```

</details>
