from contextlib import asynccontextmanager
from time import monotonic

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException

from abstractions.abstraction import ILayer
from configurations.auth import service_tokens
from configurations.security import SecurityPolicy
from constants.api.definition import APIS
from constants.model import Model
from constants.request_headers import header_parameters
from controllers.api.v1 import CONTROLLERS
from controllers.responses import failure
from decorators.access import Role, RoutePolicy
from dependencies.middleware import MiddlewareDependency
from dependencies.repository import RepositoryBinding
from dependencies.repository import RepositoryDependency
from dependencies.services import accounts, credentials, security
from exceptions.app import ApplicationError
from factories.services import ServiceFactory
from middlewares.request.context import bind_context
from middlewares.security import security_headers
from services.warehouse import Warehouse
from utilities.hmac import DeviceHMAC


class Application(FastAPI):
    """Configure a single warehouse API with independent services and routes."""

    @ILayer.step(__name__, "application.create")
    def __init__(
        self,
        warehouse,
        token=None,
        operator_token=None,
        *,
        clock=monotonic,
        policy=None,
    ):
        tokens = service_tokens(token, operator_token)
        policy = policy or SecurityPolicy.from_env()
        device_signer = DeviceHMAC.from_env(production=policy.production)
        routes = RoutePolicy(CONTROLLERS)
        if {c.definition.operation_id: c.definition for c in CONTROLLERS} != {
            a.operation_id: a for a in APIS
        } or len(CONTROLLERS) != len(APIS):
            raise ValueError("Controller and API registries disagree")

        if isinstance(warehouse, Warehouse):
            factory = warehouse.repository_factory
            products = warehouse.product_binding
        else:
            factory = None
            products = RepositoryBinding(Model.PRODUCT, factory)
        stores = RepositoryDependency("security").resolve(factory, repository_factory=factory)
        try:
            services = ServiceFactory.build(
                warehouse, clock, policy.blocked_users, stores, factory, products
            )
        except BaseException:
            stores.close()
            raise

        @asynccontextmanager
        async def lifespan(_app):
            try:
                yield
            finally:
                stores.close()
            # Uvicorn drains requests before graceful shutdown and skips this on forced exit.
            # Interpreter teardown alone can leave a WAL behind on Python 3.11.
            warehouse.checkpoint()

        super().__init__(
            title="Verified warehouse",
            lifespan=lifespan,
            openapi_url=None if policy.production else "/openapi.json",
        )
        self.state.services = services
        self.add_middleware(
            MiddlewareDependency("access").resolve(),
            credentials=credentials.resolve(services),
            security=security.resolve(services),
            accounts=accounts.resolve(services),
            tokens=tokens,
            clock=clock,
            routes=routes,
            policy=policy,
        )

        self.add_middleware(MiddlewareDependency("request_context").resolve(), signer=device_signer)

        self._register_error_handlers()
        for controller in CONTROLLERS:
            controller.register(self.router)
        self._configure_openapi(routes)

    def _register_error_handlers(self):
        @self.exception_handler(RequestValidationError)
        async def invalid_request(request, error):
            # Validation errors can contain the submitted password or entire request.
            return failure(request.scope, HTTPException(422, "Invalid request"))

        @self.exception_handler(HTTPException)
        @self.exception_handler(ApplicationError)
        async def expected_error(request, error):
            return failure(request.scope, error)

        @self.exception_handler(Exception)
        async def internal_error(request, error):
            # Starlette invokes this outer handler after the request middleware has unwound.
            with bind_context(request.scope["state"]):
                return failure(
                    request.scope,
                    HTTPException(500, "Internal server error"),
                    security_headers(request.scope),
                )

    def _configure_openapi(self, routes):
        # Middleware enforces credentials before parsing, including on documentation routes.
        schema = self.openapi()
        schema["components"]["securitySchemes"] = {
            "Bearer": {"type": "http", "scheme": "bearer"}
        }
        for path, operations in schema["paths"].items():
            for method, operation in operations.items():
                operation.setdefault("parameters", []).extend(header_parameters())
                if routes.roles[method.upper(), path] is not Role.PUBLIC:
                    operation["security"] = [{"Bearer": []}]
