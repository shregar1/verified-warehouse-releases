import hashlib
import json
import logging
from contextlib import contextmanager
from decimal import Decimal
from threading import Lock

from abstractions.abstraction import actor
from constants.model import Model
from dependencies.dto import DTODependency
from dependencies.exception import ExceptionDependency
from dependencies.repository import RepositoryBinding
from dependencies.utility import UtilityDependency
from dtos.repository.releases import ReplayKey
from dtos.service.releases import ProductQuery, RefreshClaim, RefreshCommand
from exceptions import app
from exceptions.warehouse import ContractError, PublicationError, StaleRelease
from services.abstraction import IService

stage = UtilityDependency("stage").get()


logger = logging.getLogger(__name__)


def _rows(rows):
    # Decimals travel as strings so money keeps its exact value.
    return [[str(value) if isinstance(value, Decimal) else value for value in row] for row in rows]


class ReleaseService(IService):
    """One admission lock and build budget for every request to this app."""

    refresh_claim_dto = DTODependency(RefreshClaim)
    replay_key_dto = DTODependency(ReplayKey)

    def __init__(self, warehouse, clock, *, product_repository=None, product_binding=None):
        self._repository = product_repository
        self._products = product_binding or RepositoryBinding(Model.PRODUCT, None)
        self.warehouse = warehouse
        self.refreshing = Lock()
        self.builds = UtilityDependency("budget")(10, clock)

    @property
    def product_repository(self):
        return self._repository if self._repository is not None else self._products.get()

    @IService.step(__name__, "releases.reader")
    def reader(self):
        try:
            return self.warehouse.reader()
        except PublicationError as error:
            logger.warning("Release unavailable error=%s", type(error).__name__)
            raise ExceptionDependency.create(app.ReleaseUnavailable) from error

    @IService.step(__name__, "releases.health")
    def health(self):
        self.warehouse.active()

    @IService.step(__name__, "releases.release")
    def release(self):
        return self.reader().release

    @IService.step(__name__, "releases.products")
    def products(self):
        return self.product_repository.products

    @stage(logger, "product")
    def product_reader(self, query: ProductQuery):
        name = query.name
        if name not in self.product_repository.products:
            raise ExceptionDependency.create(app.UnknownProduct)
        # One reader serves the whole response, so count and sample share a release.
        pinned = self.reader()
        if name not in pinned.release.artifacts:  # declared after this release was published
            raise ExceptionDependency.create(app.ProductUnavailable)
        return pinned

    @stage(logger, "releases.sample")
    def sample(self, reader, name):
        return _rows(reader.sample(name))

    @stage(logger, "releases.prune")
    def prune(self):
        self.warehouse.prune()

    @stage(logger, "releases.build")
    def build(self, products):
        return self.warehouse.build(self.warehouse.active(), products)

    @stage(logger, "releases.publish")
    def publish(self, candidate, replay=None):
        if replay:
            return self.warehouse.publish(candidate, replay=replay)
        return self.warehouse.publish(candidate)

    @contextmanager
    def claim(self, body: RefreshCommand):
        if not self.request_idempotency_key:
            yield self.refresh_claim_dto()
            return
        identity = actor.get()
        if identity is None:
            raise ExceptionDependency.create(app.AccessDenied)
        scope = [
            "POST /refresh",
            identity.user_urn,
            identity.username,
            identity.role,
            self.request_idempotency_key,
        ]
        key = hashlib.sha256(json.dumps(scope).encode()).hexdigest()
        payload = hashlib.sha256(json.dumps(sorted(set(body.products))).encode()).hexdigest()
        # The warehouse owns the DuckDB file exclusively. Claim before lookup
        # and retain ownership until publication commits or rolls back.
        warehouse = self.warehouse
        with warehouse.claim_lock:
            if key in warehouse.refresh_claims:
                raise ExceptionDependency.create(app.ReplayInProgress)
            warehouse.refresh_claims.add(key)
        try:
            stored = warehouse.replay(key)
            if stored and stored.request_hash != payload:
                raise ExceptionDependency.create(app.ReplayMismatch)
            if stored:
                logger.info("Replaying refresh release=%s", stored.release.id)
            yield self.refresh_claim_dto(
                self.replay_key_dto(scope_hash=key, request_hash=payload),
                stored.release if stored else None,
            )
        finally:
            with warehouse.claim_lock:
                warehouse.refresh_claims.remove(key)

    @contextmanager
    def admit(self, body: RefreshCommand):
        with self.step(logger.name, "refresh"):
            unknown = sorted(set(body.products) - self.product_repository.products.keys())
            if unknown:
                raise ExceptionDependency.create(app.InvalidProducts)
            # A second build would only lose the publication race, after doing all the work.
            if not self.refreshing.acquire(blocking=False):
                raise ExceptionDependency.create(app.RefreshBusy)
            try:
                self.builds.take()
                logger.info("refresh requested=%s", sorted(set(body.products)))
                yield
            except StaleRelease as error:
                logger.warning("Stale refresh")
                raise ExceptionDependency.create(app.ReleaseChanged) from error
            except (ContractError, PublicationError) as error:
                logger.error("Refresh failed error=%s", type(error).__name__)
                raise ExceptionDependency.create(app.RefreshFailed) from error
            finally:
                self.refreshing.release()
