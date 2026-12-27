"""Serve verified warehouse releases over HTTP from the single coordinator process."""

import argparse
import logging
import os
import secrets
import signal
from decimal import Decimal
from pathlib import Path
from threading import Lock

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from products import PRODUCTS
from warehouse import ContractError, PublicationError, StaleRelease, Warehouse

LOOPBACK = ("127.0.0.1", "::1", "localhost")


class Refresh(BaseModel, extra="forbid"):  # a misspelled key would refresh nothing and answer 200
    products: list[str] = []


def _release(release):
    return {"id": release.id, "artifacts": dict(release.artifacts)}


def _rows(rows):
    # Decimals travel as strings so money keeps its exact value.
    return [[str(value) if isinstance(value, Decimal) else value for value in row] for row in rows]


def create_app(warehouse, token=None):
    app = FastAPI(title="Verified warehouse")
    refreshing = Lock()

    @app.middleware("http")
    async def authorize(request, call_next):
        # Before routing, so a caller without the token is answered before its body is read or any page is served.
        # Compared as the bytes the client sent: compare_digest rejects the non-ASCII text a header can carry.
        supplied = request.headers.get("authorization", "").encode("latin-1")
        allowed = not token or secrets.compare_digest(supplied, os.fsencode(f"Bearer {token}"))
        if allowed or request.scope["path"] == "/health":
            response = await call_next(request)
        else:
            response = JSONResponse({"detail": "A valid bearer token is required"}, 401, {"WWW-Authenticate": "Bearer"})
        if not allowed:  # an open connection would let the caller go on sending, or hold up a stop
            response.headers["Connection"] = "close"
        return response

    def reader():
        try:
            return warehouse.reader()
        except PublicationError as error:
            raise HTTPException(503, str(error)) from error

    @app.get("/health")
    def health():
        return {"status": "ok", "source": warehouse.source, "release": warehouse.active().id}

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
    def product(name: str):
        if name not in PRODUCTS:
            raise HTTPException(404, f"Unknown product: {name}")
        # One reader serves the whole response, so count and sample share a release.
        pinned = reader()
        if name not in pinned.release.artifacts:  # declared after this release was published
            raise HTTPException(404, f"{name} is not in release {pinned.release.id}")
        return {
            "product": name,
            "release": pinned.release.id,
            "artifact": pinned.release.artifacts[name],
            "rows": pinned.count(name),
            "sample": _rows(pinned.sample(name)),
        }

    @app.post("/refresh")
    def refresh(body: Refresh):
        unknown = sorted(set(body.products) - PRODUCTS.keys())
        if unknown:
            raise HTTPException(422, f"Unknown products: {unknown}")
        # A second build would only lose the publication race, after doing all the work.
        if not refreshing.acquire(blocking=False):
            raise HTTPException(409, "Another refresh is running")
        try:
            # Before the build, so versions that earlier refreshes superseded or abandoned go first.
            warehouse.prune()
            candidate = warehouse.build(warehouse.active(), body.products)
            return _release(warehouse.publish(candidate))
        except StaleRelease as error:
            raise HTTPException(409, str(error)) from error
        except (ContractError, PublicationError) as error:
            raise HTTPException(500, str(error)) from error
        finally:
            refreshing.release()

    return app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path(".demo/warehouse.duckdb"))
    parser.add_argument("--scale", type=float, default=1)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    token = os.environ.get("WAREHOUSE_TOKEN", "").strip()  # a secret file often ends in a newline no header can carry
    if not token and args.host not in LOOPBACK:
        parser.error("set WAREHOUSE_TOKEN before listening beyond this machine")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s:     %(message)s")
    if not token:
        logging.warning("No WAREHOUSE_TOKEN: any caller that reaches this port can read and refresh.")

    args.db.parent.mkdir(parents=True, exist_ok=True)
    warehouse = Warehouse(args.db, args.scale)
    if warehouse.active().id is None:
        warehouse.prune()  # or a first build that dies on every start fills the disk
        logging.info("No release yet: building and publishing all products.")
        warehouse.publish(warehouse.build(warehouse.active(), ()))
    app = create_app(warehouse, token)
    # Until here SIGTERM ends the process at once, and the next start recovers. uvicorn handles both signals while it
    # serves, and a later one must not cut the exit short. There is no close(): a second Ctrl-C can return while a
    # refresh still runs, and closing under it hangs.
    for stop in (signal.SIGINT, signal.SIGTERM):
        signal.signal(stop, signal.SIG_IGN)
    # workers=1: the warehouse allows one process, whatever WEB_CONCURRENCY says.
    uvicorn.run(app, host=args.host, port=args.port, workers=1)


if __name__ == "__main__":
    main()
