"""Serve verified warehouse releases over HTTP from the single coordinator process."""

import argparse
import logging
import os
import signal
from contextlib import asynccontextmanager
from decimal import Decimal
from pathlib import Path
from threading import Lock
from time import monotonic
from typing import Annotated

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from access import Access, Budget, NO_STORE, service_tokens
from accounts import Accounts
from products import PRODUCTS
from tracing import RequestFilter, stage
from warehouse import ContractError, PublicationError, StaleRelease, Warehouse

logger = logging.getLogger(__name__)


class Refresh(BaseModel, extra="forbid"):  # a misspelled key would refresh nothing and answer 200
    products: list[Annotated[str, Field(max_length=64)]] = Field(default_factory=list, max_length=32)


def _release(release):
    return {"id": release.id, "artifacts": dict(release.artifacts)}


def _rows(rows):
    # Decimals travel as strings so money keeps its exact value.
    return [[str(value) if isinstance(value, Decimal) else value for value in row] for row in rows]


def create_app(warehouse, token=None, operator_token=None, *, clock=monotonic):
    tokens = service_tokens(token, operator_token)
    accounts = Accounts(f"{warehouse.path}.auth.sqlite3")

    @asynccontextmanager
    async def lifespan(app):
        yield
        # Uvicorn drains requests before graceful shutdown and skips this on forced exit.
        # Interpreter teardown alone can leave a WAL behind on Python 3.11.
        warehouse.checkpoint()

    app = FastAPI(title="Verified warehouse", lifespan=lifespan)
    app.add_middleware(Access, accounts=accounts, tokens=tokens, clock=clock)
    refreshing = Lock()
    builds = Budget(10, clock)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request, error):
        # Validation errors can contain the submitted password or entire request.
        return JSONResponse({"detail": "Invalid request"}, 422)

    @app.exception_handler(Exception)
    async def internal_error(request, error):
        return JSONResponse({"detail": "Internal server error"}, 500,
                            headers={**NO_STORE, "X-Request-ID": request.state.request_id})

    app.post("/auth/users", status_code=201)(accounts.create)
    app.delete("/auth/users/{username}")(accounts.remove)
    app.post("/auth/login")(accounts.login)
    app.post("/auth/logout")(accounts.logout)

    @app.get("/auth/me")
    def me(request: Request):
        identity = request.state.identity
        return {"username": identity.username, "role": identity.role}

    def reader():
        try:
            return warehouse.reader()
        except PublicationError as error:
            logger.warning("Release unavailable error=%s", type(error).__name__)
            raise HTTPException(503, "Release unavailable") from error

    @app.get("/health")
    def health():
        warehouse.active()
        return {"status": "ok"}

    @app.get("/release")
    def release():
        return _release(reader().release)

    @app.get("/products")
    def products():
        return {
            name: {"owner": product.owner, "dependencies": product.dependencies, "grain": product.grain}
            for name, product in PRODUCTS.items()
        }

    @app.get("/products/{name}")
    @stage(logger, "product")
    def product(name: str):
        if name not in PRODUCTS:
            raise HTTPException(404, "Unknown product")
        # One reader serves the whole response, so count and sample share a release.
        pinned = reader()
        if name not in pinned.release.artifacts:  # declared after this release was published
            raise HTTPException(404, "Product unavailable")
        return {
            "product": name,
            "release": pinned.release.id,
            "artifact": pinned.release.artifacts[name],
            "rows": pinned.count(name),
            "sample": _rows(pinned.sample(name)),
        }

    @app.post("/refresh")
    @stage(logger, "refresh")
    def refresh(body: Refresh):
        unknown = sorted(set(body.products) - PRODUCTS.keys())
        if unknown:
            raise HTTPException(422, "Unknown products")
        # A second build would only lose the publication race, after doing all the work.
        if not refreshing.acquire(blocking=False):
            raise HTTPException(409, "Another refresh is running")
        try:
            builds.take()
            logger.info("refresh requested=%s", sorted(set(body.products)))
            # Before the build, so versions that earlier refreshes superseded or abandoned go first.
            warehouse.prune()
            candidate = warehouse.build(warehouse.active(), body.products)
            return _release(warehouse.publish(candidate))
        except StaleRelease as error:
            logger.warning("Stale refresh")
            raise HTTPException(409, "Release changed, retry refresh") from error
        except (ContractError, PublicationError) as error:
            logger.error("Refresh failed error=%s", type(error).__name__)
            raise HTTPException(500, "Refresh failed") from error
        finally:
            refreshing.release()

    # Middleware enforces credentials before parsing, including on documentation routes.
    schema = app.openapi()
    schema["components"]["securitySchemes"] = {"Bearer": {"type": "http", "scheme": "bearer"}}
    for path, operations in schema["paths"].items():
        if path not in ("/health", "/auth/login"):
            for operation in operations.values():
                operation["security"] = [{"Bearer": []}]
    return app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path(".demo/warehouse.duckdb"))
    parser.add_argument("--scale", type=float, default=1)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    token = os.environ.get("WAREHOUSE_TOKEN")
    operator = os.environ.get("WAREHOUSE_OPERATOR_TOKEN")
    try:
        service_tokens(token, operator)
    except ValueError as error:
        parser.error(str(error))
    # Uvicorn would otherwise log a second traceback containing arbitrary exception text.
    def redact_exception(record):
        if record.exc_info:
            record.exc_info = None
            record.exc_text = None
        return True

    logging.getLogger("uvicorn.error").addFilter(redact_exception)
    handler = logging.StreamHandler()
    handler.addFilter(RequestFilter())
    logging.basicConfig(level=logging.INFO, handlers=[handler],
                        format="%(asctime)s %(levelname)s %(name)s request_id=%(request_id)s %(message)s")

    args.db.parent.mkdir(parents=True, exist_ok=True)
    warehouse = Warehouse(args.db, args.scale)
    if warehouse.active().id is None:
        warehouse.prune()  # or a first build that dies on every start fills the disk
        logging.info("No release yet: building and publishing all products.")
        warehouse.publish(warehouse.build(warehouse.active(), ()))
    app = create_app(warehouse, token, operator)
    # Until here SIGTERM ends the process at once, and the next start recovers. uvicorn handles both signals while it
    # serves, and a later one must not cut the exit short. There is no close(): a second Ctrl-C can return while a
    # refresh still runs, and closing under it hangs.
    for stop in (signal.SIGINT, signal.SIGTERM):
        signal.signal(stop, signal.SIG_IGN)
    # workers=1: the warehouse allows one process, whatever WEB_CONCURRENCY says.
    uvicorn.run(app, host=args.host, port=args.port, workers=1, limit_concurrency=64, access_log=False)


if __name__ == "__main__":
    main()
