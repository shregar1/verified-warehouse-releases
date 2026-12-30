from contextlib import asynccontextmanager
from time import monotonic

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException

from abstractions.abstraction import ILayer
from configurations.auth import service_tokens
from configurations.security import SecurityPolicy
from constants.model import Model
from constants.request_headers import header_parameters
from controllers.api.v1 import CONTROLLERS
from controllers.responses import failure
from decorators.access import Role, RoutePolicy
from dependencies.repository import RepositoryBinding
from exceptions.app import ApplicationError
from factories.services import Services
from middlewares.access import Access
from middlewares.request.context import RequestContextMiddleware, bind_context
from middlewares.security import security_headers
from orchestrator.warehouse import Warehouse
from repositories.security import SecurityStores
from services.credentials import CredentialsPolicy
from utilities.hmac import DeviceHMAC


@ILayer.step(__name__, "application.create")
def create_app(warehouse, token=None, operator_token=None, *, clock=monotonic, policy=None):
    tokens = service_tokens(token, operator_token)
    policy = policy or SecurityPolicy.from_env()
    device_signer = DeviceHMAC.from_env(production=policy.production)
    routes = RoutePolicy(CONTROLLERS)

    credentials = CredentialsPolicy()
    if isinstance(warehouse, Warehouse):
        factory = warehouse.repository_factory
        products = warehouse.product_binding
    else:
        factory = None
        products = RepositoryBinding(Model.PRODUCT, factory)
    stores = SecurityStores(repository_factory=factory)
    try:
        services = Services.build(warehouse, clock, policy.blocked_users, stores, factory, products)
    except BaseException:
        stores.close()
        raise

    @asynccontextmanager
    async def lifespan(app):
        try:
            yield
        finally:
            stores.close()
        # Uvicorn drains requests before graceful shutdown and skips this on forced exit.
        # Interpreter teardown alone can leave a WAL behind on Python 3.11.
        warehouse.checkpoint()

    app = FastAPI(
        title="Verified warehouse",
        lifespan=lifespan,
        openapi_url=None if policy.production else "/openapi.json",
    )
    app.state.services = services
    app.add_middleware(
        Access,
        credentials=credentials,
        stores=stores,
        accounts=services.accounts,
        tokens=tokens,
        clock=clock,
        routes=routes,
        policy=policy,
    )

    app.add_middleware(RequestContextMiddleware, signer=device_signer)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request, error):
        # Validation errors can contain the submitted password or entire request.
        return failure(request.scope, HTTPException(422, "Invalid request"))

    @app.exception_handler(HTTPException)
    @app.exception_handler(ApplicationError)
    async def expected_error(request, error):
        return failure(request.scope, error)

    @app.exception_handler(Exception)
    async def internal_error(request, error):
        # Starlette invokes this outer handler after the request middleware has unwound.
        with bind_context(request.scope["state"]):
            return failure(
                request.scope, HTTPException(500, "Internal server error"), security_headers(request.scope)
            )

    for controller in CONTROLLERS:
        controller.register(app.router)

    # Middleware enforces credentials before parsing, including on documentation routes.
    schema = app.openapi()
    schema["components"]["securitySchemes"] = {"Bearer": {"type": "http", "scheme": "bearer"}}
    for path, operations in schema["paths"].items():
        for method, operation in operations.items():
            operation.setdefault("parameters", []).extend(header_parameters())
            if routes.roles[method.upper(), path] is not Role.PUBLIC:
                operation["security"] = [{"Bearer": []}]
    return app
