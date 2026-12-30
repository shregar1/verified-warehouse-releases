from contextlib import asynccontextmanager
from time import monotonic

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from configurations.auth import service_tokens
from controllers.api.v1 import CONTROLLERS
from factories.services import Services
from middlewares.access import NO_STORE, Access


def create_app(warehouse, token=None, operator_token=None, *, clock=monotonic):
    tokens = service_tokens(token, operator_token)
    services = Services.build(warehouse, clock)

    @asynccontextmanager
    async def lifespan(app):
        yield
        # Uvicorn drains requests before graceful shutdown and skips this on forced exit.
        # Interpreter teardown alone can leave a WAL behind on Python 3.11.
        warehouse.checkpoint()

    app = FastAPI(title="Verified warehouse", lifespan=lifespan)
    app.state.services = services
    app.add_middleware(Access, accounts=services.accounts, tokens=tokens, clock=clock)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request, error):
        # Validation errors can contain the submitted password or entire request.
        return JSONResponse({"detail": "Invalid request"}, 422)

    @app.exception_handler(Exception)
    async def internal_error(request, error):
        return JSONResponse(
            {"detail": "Internal server error"},
            500,
            headers={**NO_STORE, "X-Request-ID": request.state.request_id},
        )

    for controller in CONTROLLERS:
        controller.register(app.router)

    # Middleware enforces credentials before parsing, including on documentation routes.
    schema = app.openapi()
    schema["components"]["securitySchemes"] = {"Bearer": {"type": "http", "scheme": "bearer"}}
    for path, operations in schema["paths"].items():
        if path not in ("/health", "/auth/login"):
            for operation in operations.values():
                operation["security"] = [{"Bearer": []}]
    return app
