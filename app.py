"""Assemble the FastAPI routes, middleware and application-scoped providers.

Instantiate Application with the resources for one deployment. Importing this module does not start an HTTP server.

Class:
    Application: Assemble the FastAPI routes, middleware and application-scoped providers.

Method:
    None.

Var:
    None.

Example:
    >>> from app import Application
    >>> from inspect import signature
    >>> 'warehouse' in signature(Application).parameters
    True
"""

import os
from contextlib import asynccontextmanager
from time import monotonic

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException

from abstractions.abstraction import ILayer
from configurations.auth import service_tokens
from configurations.runtime import DEFAULT_MAX_IN_FLIGHT
from configurations.security import SecurityPolicy
from constants.api.definition import APIS
from constants.model import Model
from constants.request_headers import header_parameters
from controllers.api.v1 import CONTROLLERS
from controllers.responses import failure
from decorators.access import Role, RoutePolicy
from dependencies.exception import ExceptionDependency
from dependencies.repository import RepositoryBinding
from dependencies.repository import RepositoryDependency
from dependencies.utility import UtilityDependency
from exceptions.app import ApplicationError
from factories.middleware import MiddlewareFactory
from factories.services import ServiceFactory
from middlewares.request.context import bind_context
from middlewares.security import security_headers
from services.warehouse import Warehouse
from utilities.performance import monitor_loop, snapshot


class Application(FastAPI):
    """Assemble the FastAPI routes, middleware and application-scoped providers.

    Attributes:
        None.

    Methods:
        None.

    Example:
        >>> from app import Application
        >>> from inspect import signature
        >>> 'warehouse' in signature(Application).parameters
        True
    """

    @ILayer.step(__name__, "application.create")
    def __init__(
        self,
        warehouse,
        token=None,
        operator_token=None,
        *,
        clock=monotonic,
        policy=None,
        max_in_flight=DEFAULT_MAX_IN_FLIGHT,
        read_limit=None,
    ):
        """Configure application resources, request handling and route registration.

        Args:
            warehouse (Warehouse): Owner of the warehouse connection and publication state.
            token (Any): Token associated with the operation.
            operator_token (str | None): Credential for privileged warehouse operations.
            clock (Callable): Time source used to evaluate expiry or elapsed time.
            policy (Any): Policy.
            max_in_flight (int): Maximum simultaneous HTTP requests for this application.
            read_limit (int | None): Separate service-reader GET quota for a local benchmark only.

        Returns:
            None.

        Raises:
            ValueError: Invalid request limits, production benchmark override or inconsistent routes.
        """
        if type(max_in_flight) is not int or max_in_flight < 1:
            raise ValueError("max_in_flight must be a positive integer")
        tokens = service_tokens(token, operator_token)
        policy = policy or SecurityPolicy.from_env()
        if read_limit is not None:
            if type(read_limit) is not int or read_limit < 1:
                raise ValueError("read_limit must be a positive integer")
            if policy.production:
                raise ValueError("read_limit is unavailable in production")
        device_signer = UtilityDependency("device_hmac").get().from_env(production=policy.production)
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
            middleware = MiddlewareFactory.build_stack(
                services=services,
                signer=device_signer,
                tokens=tokens,
                clock=clock,
                routes=routes,
                policy=policy,
                request_slots=UtilityDependency("request_budget")(
                    max_in_flight, deadline=int(os.getenv("HTTP_READ_TIMEOUT_SECONDS", "30")),
                    target_ms=int(os.getenv("HTTP_ADAPTIVE_TARGET_MS", "0")),
                ),
                read_limit=read_limit,
            )
        except BaseException:
            stores.close()
            raise

        @asynccontextmanager
        async def lifespan(_app):
            """Manage application startup and release resources during shutdown.

            Args:
                _app (Any): App.

            Returns:
                Iterator: Values yielded during lifespan.

            Raises:
                None.
            """
            try:
                async with monitor_loop():
                    yield
            finally:
                stores.close()
            # Uvicorn drains requests before graceful shutdown and skips this on forced exit.
            # Interpreter teardown alone can leave a WAL behind on Python 3.11.
            warehouse.checkpoint()

        super().__init__(
            title="Verified warehouse",
            lifespan=lifespan,
            middleware=middleware,
            openapi_url=None if policy.production else "/openapi.json",
        )
        self.state.performance_snapshot = snapshot
        self.state.services = services
        self.state.repository_factory = factory
        self._register_error_handlers()
        for controller in CONTROLLERS:
            controller.register(self.router)
        self._configure_openapi(routes)

    def _register_error_handlers(self):
        """Translate request and application failures into the API response format.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        @self.exception_handler(RequestValidationError)
        async def invalid_request(request, error):
            # Validation errors can contain the submitted password or entire request.
            """Translate input validation failures into a client-safe error response.

            Args:
                request (Request): Incoming request and its scoped state.
                error (Any): Failure to report or translate.

            Returns:
                Any: Invalid request result.

            Raises:
                None.
            """
            return failure(
                request.scope, ExceptionDependency.create(HTTPException, 422, "Invalid request")
            )

        @self.exception_handler(HTTPException)
        @self.exception_handler(ApplicationError)
        async def expected_error(request, error):
            """Map a known exception to its declared HTTP response.

            Args:
                request (Request): Incoming request and its scoped state.
                error (Any): Failure to report or translate.

            Returns:
                Any: Expected error result.

            Raises:
                None.
            """
            return failure(request.scope, error)

        @self.exception_handler(Exception)
        async def internal_error(request, error):
            # Starlette invokes this outer handler after the request middleware has unwound.
            """Hide unexpected failure details behind a generic server error.

            Args:
                request (Request): Incoming request and its scoped state.
                error (Any): Failure to report or translate.

            Returns:
                Any: Internal error result.

            Raises:
                None.
            """
            with bind_context(request.scope["state"]):
                return failure(
                    request.scope,
                    ExceptionDependency.create(HTTPException, 500, "Internal server error"),
                    security_headers(request.scope),
                )

    def _configure_openapi(self, routes):
        # Middleware enforces credentials before parsing, including on documentation routes.
        """Describe request headers and authentication in the generated OpenAPI document.

        Args:
            routes (Any): Operations registered with the application.

        Returns:
            None.

        Raises:
            None.
        """
        schema = self.openapi()
        # Keep internal Python interface inventories out of the public API contract.
        for model in schema["components"].get("schemas", {}).values():
            if "\n\nAttributes:\n" in model.get("description", ""):
                model.pop("description")
        schema["components"]["securitySchemes"] = {"Bearer": {"type": "http", "scheme": "bearer"}}
        for path, operations in schema["paths"].items():
            for method, operation in operations.items():
                if "\n\nArgs:\n" in operation.get("description", ""):
                    operation.pop("description")
                operation.setdefault("parameters", []).extend(header_parameters())
                if routes.roles[method.upper(), path] is not Role.PUBLIC:
                    operation["security"] = [{"Bearer": []}]
