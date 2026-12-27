# Warehouse (Python)

Warehouse is a FastAPI backend for a verified warehouse, being built on this scaffold. It serves one operation so far, `GET /api/v1/release/fetch`, which answers 503 `WAREHOUSE_UNAVAILABLE` because nothing opens a warehouse yet.

## Run locally

Use Python 3.11 or newer and uv (CI pins uv 0.11.6). From a fresh checkout run

```sh
make install
cp .env.example .env
make simulate
make run
```

Open [the development API docs](http://127.0.0.1:8000/docs). `make run` and the `warehouse-api` command load `.env` from the current directory, build the application with `application.create_app()` and serve it with one worker. With no service URLs configured, the development app keeps its access logs in SQLite under `WAREHOUSE_LOCAL_DIR`. Signing keys left empty in development are random for each app instance.

`make simulate` runs the API in memory with a temporary directory, its own signing keys and no remote services. It checks that the release read refuses a caller without credentials and tells a signed-in one that no warehouse is open. The installed command is `warehouse-simulate --strict`. Strict mode fails on errors, an empty suite or a missing API journey.

### Try an authenticated request

For local testing only, stop any existing development server and run this in a fresh shell using the example settings. It creates temporary keys for the server and prints one development token.

```sh
export JWT_SECRET="$(.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(48))')"
export JWT_REFRESH_SECRET="$(.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(48))')"
.venv/bin/python -c 'from utilities.security.jwt import JWTUtility; print(JWTUtility().create_access_token("local-admin", user_type_code="ADMIN"))'
make run
```

Paste the token into **Authorize** in the development docs and call `GET /api/v1/release/fetch`. It allows the `ADMIN`, `ENGINEER` and `ANALYST` user types and returns 503 with `WAREHOUSE_UNAVAILABLE`. Missing or invalid credentials return 401 and other roles 403. Match `transactionUrn` to the `x-transaction-urn` header and server log when investigating failures.

## Verify changes

`make check` runs Ruff lint and format checks, pytest and the strict simulation. Set `WAREHOUSE_TEST_DATABASE_URL` and `WAREHOUSE_TEST_REDIS_URL` **only to disposable test services** to include the integration tests. They create tables and write test data. Without those URLs, the integration tests skip. [CI](.github/workflows/checks.yml) runs both Python 3.11 and 3.13 with PostgreSQL 17 and Redis 7, then tests the installed wheel and minimal distribution outside the checkout's import path.

## Deploy

The [release runbook](docs/release.md) covers the locked wheel, Linux service, staging checks, promotion and automatic rollback. See also [monitoring](docs/monitoring.md) and [optional MCP](docs/mcp.md). The manual setup below explains the underlying service requirements.

1. Build the locked runtime with `uv sync --locked --no-editable --extra aws`. Production entry points require `WAREHOUSE_ENV=production`, `WAREHOUSE_STAGE` set to staging or production, a dedicated `METRICS_TOKEN`, an absolute `WAREHOUSE_DATABASE` (or an `md:` name with `WAREHOUSE_ALLOW_MOTHERDUCK=true`) and an explicit `WAREHOUSE_MEMORY_LIMIT`. Managed deployments also require `WAREHOUSE_INGRESS_URL`.
2. PostgreSQL and a shared Redis are optional. `DATABASE_URL`, with one explicit host and database, keeps the access logs there. Without it they go to SQLite, in `middleware.sqlite3` under `WAREHOUSE_LOCAL_DIR`, and production then requires an absolute directory there, such as `/var/lib/warehouse`. The service account must be able to write it. A unit with `ProtectSystem=strict`, such as `deploy/warehouse.service`, needs `StateDirectory=warehouse` or `ReadWritePaths=` for that.
3. Set independent random `JWT_SECRET` and `JWT_REFRESH_SECRET` values of at least 32 bytes each. Share the appropriate keys with the trusted issuer and across workers. The API expects HS256 bearer tokens and has no public login or token endpoint. Required claims are `sub`, `iss` (default `warehouse`), `aud` (default `warehouse-api`), `iat`, `exp`, `jti` and `type=access`. `user_type_code` decides what a caller may use. Include `tenant_urn` when applying tenant policy.
4. With PostgreSQL, follow the [first installation and upgrade procedure](docs/release.md#first-installation-or-upgrade-from-an-unmanaged-release). Back up existing data, confirm the migration and runtime targets match and apply migrations. The application needs INSERT on `public.transaction_log` and `public.staff_access_log`. Append numbered migrations and leave released SQL unchanged.
5. Run the server behind your TLS ingress with the `warehouse-api` command. It listens on `HOST` and `PORT`, by default `127.0.0.1:8000`, runs one worker, reads no proxy headers and writes no access log. Set `TRUSTED_PROXY_CIDRS` to the ingress addresses that supply client IPs. Set ingress timeouts, rate limits, HTTPS headers and an aggregate request limit.
6. Check `GET /health` for liveness and `GET /ready` for readiness. Both are public. Readiness returns 503 when the access log store cannot be reached or lacks its tables, when PostgreSQL is a standby or read-only or its role may not insert into them, when the SQLite file or its directory is not writable, or before the first configured blacklist load. It writes nothing, so also watch `warehouse_transaction_log_drops_total` and `warehouse_staff_access_log_failures_total`, which count failed writes. Monitor latency, 5xx responses and policy refresh failures.

For rollback, drain the new workers and restore the previous application release.

### HTTP logging

With `DATABASE_URL` configured, migration `0001_middleware_logs.sql` creates `public.transaction_log` and `public.staff_access_log`. Give the runtime role INSERT on both. Readiness checks these grants. Without PostgreSQL the same rows go to `middleware.sqlite3` in `WAREHOUSE_LOCAL_DIR`. PostgreSQL failures never redirect writes to SQLite.

Each HTTP request other than `/health`, `/ready` and `/metrics` queues a transaction summary with its method, route template or `unmatched`, status, elapsed time, timestamp, transaction URN and available user and tenant identifiers. A bounded worker batches inserts and drains for up to five seconds at shutdown. Overload, database errors or an abrupt shutdown can lose summaries. Each loss increments `warehouse_transaction_log_drops_total`. A short status line for every request, probes included, also goes to stderr. Query strings, credentials and bodies are excluded.

An API definition that names `private_data` makes each successful admin read, through MCP too, wait for a committed staff access row before the response starts. A failed write returns HTTP 500 without the data. The row identifies the operation, data kind, record, user, tenant and client IP. No operation served today names one. Use the response's `X-Transaction-URN` to look up `transaction_urn` in either table. A failed staff write increments `warehouse_staff_access_log_failures_total`. Restrict access to both tables and their backups. With PostgreSQL, the supplied `warehouse-prune` timer deletes transaction summaries after 90 days and keeps staff access rows unless you pass `--staff-days`. It does not touch `middleware.sqlite3`: nothing prunes or backs up that file.

### Shared quotas and optional services

- **MongoDB** — Setting `MONGO_URL` enables the blacklist and switches config reads to MongoDB. Use `MONGO_DATABASE` to select the database. With provisioning credentials, run `.venv/bin/python -m scripts.provision_blacklist` once for indexes. To import existing JSON configs from a source checkout, run `.venv/bin/python -m scripts.import_configs`. A failed first blacklist read blocks protected requests. Subsequent failures retain the last good snapshot until `BLACKLIST_MAX_STALE_SECONDS` (default 300) elapses. Protected requests and readiness then return 503 until recovery.
- **Redis** — Set `REDIS_URL` for shared cache state. Rate limiting uses `RATE_LIMIT_REDIS_URL`, falling back to `REDIS_URL`. The default limit is 100 requests in 60 seconds per IP and per authenticated account. Authentication runs first, so rate-limit unauthenticated traffic at ingress. Probes are exempt. Missing or unavailable Redis results in worker-local state. Use shared Redis for consistent limits across workers. Only accepted quota checks charge budgets. When Redis is configured, coordination operations such as `SET NX` and `GETDEL` propagate connection failures.
- **Providers** — Extras include `aws`, `mcp`, `payments`, `images`, `faker` and `dev`. S3 listings follow pagination and accept a total `max_keys` limit. SQS raises `QueueError` on failure and returns an empty list on an idle poll. Check payment results and reconcile uncertain orders before retrying. LLM selection accepts `provider:model` and comma-separated `LLM_FALLBACKS`. The aliases `anthropic` and `vercel` select `claude` and `vercel_gateway`. A requested JSON schema is validated on each attempt. Stripe checkout verifies the payment URN. Supply the expected `payment_urn` when retrieving a session.

## Extend the backend

A request passes through the controller, orchestrator, service, repository and model. See [ReleaseFetchController](controllers/api/v1/release_fetch.py), [ReleaseFetchOrchestrator](orchestrator/api/v1/release_fetch.py) and [ReleaseFetchService](services/release_fetch.py) for a working example. Register a new class in `constants/layer/` and the corresponding factory. Register each API definition in `APIDefinition` (`constants/api/definition/`), its controller in `CONTROLLERS` (`controllers/api/v1/__init__.py`) and its simulation journey together.

FastAPI resolves constructor dependencies per request. Use `app.dependency_overrides` for test providers. The application lifespan closes its own clients. Callers own injected resources.

A model with `__tablename__` gets a SQLAlchemy `__table__` from its fields. For example

```python
class Order(IModel):
    __tablename__ = "order"

    id: int
    urn: UUID
    user_id: int = ForeignKeyField(references="public.user.id")
    code: str = StringField(max_length=20)
    total: Decimal = MoneyField()
    note: str | None = TextField(default=None)

    @property
    def entity(self) -> str:
        return "Order"


class OrderRepository(IRepository):
    def __init__(
        self,
        *args: Any,
        order: type[Order] = Depends(ModelDependency(key=Model.ORDER)),
        **kwargs: Any,
    ) -> None:
        super().__init__(*args, model=order, order=order, **kwargs)

    async def list_by_user(self, user_id: int) -> list[Order]:
        order = self.order.__table__
        query = select(order).where(order.c.user_id == user_id)
        return await self.run_query(
            query=query,
        )

    @property
    def entity(self) -> str:
        return "OrderRepository"
```

Pydantic validates models in Python. Column types and checks describe relational constraints such as minimum lengths, numeric bounds, multiples, uniqueness and explicit foreign keys. Mirror them in SQL migrations for direct database writes. Request-specific rules belong on DTOs.

For a locking read followed by a write, use `async with db.transaction():` in the service. Inject the same `PostgresDatabaseUtility` into each participating repository and run the operations in the same asyncio task. Nested transactions use savepoints. A repository lock requires an active transaction.

| Layer | Base class | Interface |
|---|---|---|
| `agents/` | `AgentLayer` | `IAgent` |
| `configurations/` | `ConfigurationLayer` | `IConfiguration` |
| `constants/` | `ConstantLayer` | `IConstant` |
| `controllers/` | `ControllerLayer` | `IController` |
| `decorators/` | `DecoratorLayer` | `IDecorator` |
| `dependencies/` | `DependencyLayer` | `IDependency` |
| `dtos/` | `DTOLayer` | `IDTO` |
| `exceptions/` | `ExceptionLayer` | `IException` |
| `factories/` | `FactoryLayer` | `IFactory` |
| `middlewares/` | `MiddlewareLayer` | `IMiddleware` |
| `models/` | `ModelLayer` | `IModel` |
| `orchestrator/` | `OrchestratorLayer` | `IOrchestrator` |
| `repositories/` | `RepositoryLayer` | `IRepository` |
| `services/` | `ServiceLayer` | `IService` |
| `tests/` | `TestLayer` | `ITest` |
| `utilities/` | `UtilityLayer` | `IUtility` |

## MCP

The optional MCP server offers one agent the API operations its grant allows, such as `release_fetch` for the `ANALYST` agent. See [MCP setup and the external sign-in contract](docs/mcp.md).
