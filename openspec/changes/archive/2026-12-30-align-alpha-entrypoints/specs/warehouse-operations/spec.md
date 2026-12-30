## ADDED Requirements

### Requirement: Alpha entry points
Alpha SHALL keep only main.py, app.py and startup.py as root Python files.

#### Scenario: Starting Alpha
- **WHEN** main.py constructs app.Application with the warehouse and configured credentials
- **THEN** the FastAPI application exposes the existing ten operations and preserves their schemas

#### Scenario: Running tools
- **WHEN** an operator runs scripts.demo or scripts.design_note as a Python module
- **THEN** each tool runs without legacy root modules

### Requirement: Alpha tenant and role logs
Alpha SHALL populate tenant_urn from user_urn and user_type_code from the verified role for authenticated users.

#### Scenario: Authentication succeeds
- **WHEN** an operator authenticates
- **THEN** subsequent shared logs include the verified tenant and role under the original request URN

#### Scenario: Log field selection
- **WHEN** a stage emits a log
- **THEN** use urn and reference_urn without binding any field ending in _id

### Requirement: Inherited layer context
Factory, service, exception, dependency, decorator, model, repository, configuration, middleware and constant implementations SHALL inherit their named layer and ILayer.

#### Scenario: A stored row is used during a request
- **WHEN** its storage URN differs from the request URN
- **THEN** preserve both the stored identifier and the independent request log context

### Requirement: Package boundaries and conventions
Every Python package SHALL expose its local interface through __init__.py and define it in abstraction.py. Nested interfaces SHALL inherit their immediate parent interface.

#### Scenario: Checking an import block
- **WHEN** a Python source file is checked
- **THEN** require direct imports followed by standard-library from imports, third-party from imports and local from imports in sorted groups separated by blank lines

### Requirement: Request routing rules
The architecture rules SHALL document the responsibility of each layer and the mandatory inbound and outbound paths.

#### Scenario: Adding a use case
- **WHEN** a developer adds an endpoint
- **THEN** dispatch through middleware, controller validation, orchestration and services, restrict database operations to repositories using models, and return through the controller and middleware
