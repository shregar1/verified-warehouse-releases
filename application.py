from contextlib import asynccontextmanager
from time import monotonic

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from abstractions.abstraction import ILayer
from configurations.auth import service_tokens
from configurations.security import SecurityPolicy
from controllers.api.v1 import CONTROLLERS
from decorators.access import Role, RoutePolicy
from factories.services import Services
from middlewares.access import Access
from middlewares.security import security_headers
from repositories.security import SecurityStores
from services.credentials import CredentialsPolicy


@ILayer.step(__name__, "application.create")
def create_app(warehouse, token=None, operator_token=None, *, clock=monotonic, policy=None):
    tokens = service_tokens(token, operator_token)
    policy = policy or SecurityPolicy.from_env()
    routes = RoutePolicy(CONTROLLERS)

    credentials = CredentialsPolicy()
    stores = SecurityStores()
    services = Services.build(warehouse, clock, policy.blocked_users, stores)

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

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request, error):
        # Validation errors can contain the submitted password or entire request.
        return JSONResponse({"detail": "Invalid request"}, 422)

    @app.exception_handler(Exception)
    async def internal_error(request, error):
        return JSONResponse(
            {"detail": "Internal server error"},
            500,
            headers={
                **security_headers(request.scope),
                "X-Request-ID": request.state.request_id,
                "X-Transaction-URN": request.state.request_id,
            },
        )

    for controller in CONTROLLERS:
        controller.register(app.router)

    # Middleware enforces credentials before parsing, including on documentation routes.
    schema = app.openapi()
    schema["components"]["securitySchemes"] = {"Bearer": {"type": "http", "scheme": "bearer"}}
    for path, operations in schema["paths"].items():
        for method, operation in operations.items():
            if routes.roles[method.upper(), path] is not Role.PUBLIC:
                operation["security"] = [{"Bearer": []}]
    return app
