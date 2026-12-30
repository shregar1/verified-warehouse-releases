import logging
from decimal import Decimal
from threading import Lock

from fastapi import HTTPException

from abstractions.abstraction import ILayer
from constants.warehouse.product import PRODUCTS
from dtos.request.refresh import Refresh
from exceptions.warehouse import ContractError, PublicationError, StaleRelease
from utilities.budget import Budget
from utilities.tracing import stage

logger = logging.getLogger("server")


def _release(release):
    return {"id": release.id, "artifacts": dict(release.artifacts)}


def _rows(rows):
    # Decimals travel as strings so money keeps its exact value.
    return [[str(value) if isinstance(value, Decimal) else value for value in row] for row in rows]



class ReleaseService(ILayer):
    """One admission lock and build budget for every request to this app."""

    def __init__(self, warehouse, clock):
        self.warehouse = warehouse
        self.refreshing = Lock()
        self.builds = Budget(10, clock)

    @ILayer.step(__name__, "releases.reader")
    def reader(self):
        try:
            return self.warehouse.reader()
        except PublicationError as error:
            logger.warning("Release unavailable error=%s", type(error).__name__)
            raise HTTPException(503, "Release unavailable") from error

    @ILayer.step(__name__, "releases.health")
    def health(self):
        self.warehouse.active()
        return {"status": "ok"}

    @ILayer.step(__name__, "releases.release")
    def release(self):
        return _release(self.reader().release)

    @ILayer.step(__name__, "releases.products")
    def products(self):
        return {
            name: {"owner": product.owner, "dependencies": product.dependencies, "grain": product.grain}
            for name, product in PRODUCTS.items()
        }

    @stage(logger, "product")
    def product(self, name: str):
        if name not in PRODUCTS:
            raise HTTPException(404, "Unknown product")
        # One reader serves the whole response, so count and sample share a release.
        pinned = self.reader()
        if name not in pinned.release.artifacts:  # declared after this release was published
            raise HTTPException(404, "Product unavailable")
        return {
            "product": name,
            "release": pinned.release.id,
            "artifact": pinned.release.artifacts[name],
            "rows": pinned.count(name),
            "sample": _rows(pinned.sample(name)),
        }

    @stage(logger, "refresh")
    def refresh(self, body: Refresh):
        unknown = sorted(set(body.products) - PRODUCTS.keys())
        if unknown:
            raise HTTPException(422, "Unknown products")
        # A second build would only lose the publication race, after doing all the work.
        if not self.refreshing.acquire(blocking=False):
            raise HTTPException(409, "Another refresh is running")
        try:
            self.builds.take()
            logger.info("refresh requested=%s", sorted(set(body.products)))
            # Before the build, so versions that earlier refreshes superseded or abandoned go first.
            self.warehouse.prune()
            candidate = self.warehouse.build(self.warehouse.active(), body.products)
            return _release(self.warehouse.publish(candidate))
        except StaleRelease as error:
            logger.warning("Stale refresh")
            raise HTTPException(409, "Release changed, retry refresh") from error
        except (ContractError, PublicationError) as error:
            logger.error("Refresh failed error=%s", type(error).__name__)
            raise HTTPException(500, "Refresh failed") from error
        finally:
            self.refreshing.release()
