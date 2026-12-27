"""Serve verified warehouse releases over HTTP from the single coordinator process."""

import argparse
import logging
from decimal import Decimal
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from products import PRODUCTS
from warehouse import ContractError, PublicationError, StaleRelease, Warehouse

logger = logging.getLogger("uvicorn.error")


class Refresh(BaseModel):
    products: list[str] = []


def _release(release):
    return {"id": release.id, "artifacts": dict(release.artifacts)}


def _rows(rows):
    # Decimals travel as strings so money keeps its exact value.
    return [[str(value) if isinstance(value, Decimal) else value for value in row] for row in rows]


def create_app(warehouse):
    app = FastAPI(title="Verified warehouse")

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
        try:
            candidate = warehouse.build(warehouse.active(), body.products, log=logger.info)
            return _release(warehouse.publish(candidate))
        except StaleRelease as error:
            raise HTTPException(409, str(error)) from error
        except (ContractError, PublicationError) as error:
            raise HTTPException(500, str(error)) from error

    return app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path(".demo/warehouse.duckdb"))
    parser.add_argument("--scale", type=float, default=1)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    args.db.parent.mkdir(parents=True, exist_ok=True)
    warehouse = Warehouse(args.db, args.scale)
    if warehouse.active().id is None:
        print("No release yet: building and publishing all products.", flush=True)
        warehouse.publish(warehouse.build(warehouse.active(), ()))
    # Passing the app object keeps uvicorn to one process, which the warehouse file requires.
    uvicorn.run(create_app(warehouse), host=args.host, port=args.port)


if __name__ == "__main__":
    main()
