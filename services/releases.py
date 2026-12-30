"""Admit refreshes and serve pinned reads. The warehouse shares admission across apps, while each app limits build frequency.

Use a replay claim to identify retries before admitting a build. The warehouse coordinates concurrent refreshes across application instances.

Class:
    ReleaseService: Admit refreshes and serve pinned reads. The warehouse shares admission across apps, while each app limits build frequency.

Method:
    None.

Var:
    stage (Callable): Decorator that records start, completion and failure events.
    logger (Logger): Logger for events emitted by this module.

Example:
    >>> from services.releases import ReleaseService
    >>> callable(ReleaseService.reader)
    True
"""

import hashlib
import json
import logging
from contextlib import contextmanager
from decimal import Decimal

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
    """Convert decimal values to exact strings for the wire response.

    Args:
        rows (Any): Rows returned or counted by the query.

    Returns:
        list: Rows result.

    Raises:
        None.
    """
    return [[str(value) if isinstance(value, Decimal) else value for value in row] for row in rows]


class ReleaseService(IService):
    """Admit refreshes and serve pinned reads. The warehouse shares admission across apps, while each app limits build frequency.

    Attributes:
        refresh_claim_dto (DTODependency): Injected DTO dependency.
        replay_key_dto (DTODependency): Injected DTO dependency.
        warehouse (Warehouse): Owner of the warehouse connection and publication state.
        builds (Any): Builds.
        product_repository (Any): Repository containing product definitions and materialization queries.

    Methods:
        reader() (Reader): Open a pinned reader or report that no release is available.
        health() (None): Check that the active release catalog can be read.
        release() (Release): Return the manifest held by a pinned reader.
        products() (Mapping): Return products for ReleaseService.
        product_reader(query) (Reader): Return product reader for ReleaseService.
        sample(reader, name) (Any): Sample release service.
        prune() (None): Reclaim unreferenced artifact versions before a batch begins.
        build(products) (Candidate): Stage the requested products against the latest committed release.
        publish(candidate, replay=None) (Release): Commit the verified candidate and any associated replay record.
        claim(body) (Iterator): Reserve the principal’s replay key and release it when the operation finishes.
        admit(body) (Iterator): Reserve a refresh slot and keep cleanup outside concurrent builds.

    Example:
        >>> from services.releases import ReleaseService
        >>> callable(ReleaseService.reader)
        True
    """

    refresh_claim_dto = DTODependency(RefreshClaim)
    replay_key_dto = DTODependency(ReplayKey)

    def __init__(self, warehouse, clock, *, product_repository=None, product_binding=None):
        """Initialize ReleaseService.

        Args:
            warehouse (Warehouse): Owner of the warehouse connection and publication state.
            clock (Callable): Time source used to evaluate expiry or elapsed time.
            product_repository (Any): Repository containing product definitions and materialization queries.
            product_binding (RepositoryBinding | None): Request-aware binding for the product repository.

        Returns:
            None.

        Raises:
            None.
        """
        self._repository = product_repository
        self._products = product_binding or RepositoryBinding(Model.PRODUCT, None)
        self.warehouse = warehouse
        self.builds = UtilityDependency("budget")(10, clock)

    @property
    def product_repository(self):
        """Return product repository for ReleaseService.

        Args:
            None.

        Returns:
            Any: Product repository result for ReleaseService.

        Raises:
            None.
        """
        return self._repository if self._repository is not None else self._products.get()

    @IService.step(__name__, "releases.reader")
    def reader(self):
        """Open a pinned reader or report that no release is available.

        Args:
            None.

        Returns:
            Reader: Reader result for ReleaseService.

        Raises:
            app.ReleaseUnavailable: When the underlying operation raises PublicationError.
        """
        try:
            return self.warehouse.reader()
        except PublicationError as error:
            logger.warning("Release unavailable error=%s", type(error).__name__)
            raise ExceptionDependency.create(app.ReleaseUnavailable) from error

    @IService.step(__name__, "releases.health")
    def health(self):
        """Check that the active release catalog can be read.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        self.warehouse.active()

    @IService.step(__name__, "releases.release")
    def release(self):
        """Return the manifest held by a pinned reader.

        Args:
            None.

        Returns:
            Release: Reader() release returned to the caller.

        Raises:
            None.
        """
        return self.reader().release

    @IService.step(__name__, "releases.products")
    def products(self):
        """Return products for ReleaseService.

        Args:
            None.

        Returns:
            Mapping: Product repository products returned to the caller.

        Raises:
            None.
        """
        return self.product_repository.products

    @stage(logger, "product")
    def product_reader(self, query: ProductQuery):
        """Return product reader for ReleaseService.

        Args:
            query (ProductQuery): Query.

        Returns:
            Reader: Pinned returned to the caller.

        Raises:
            app.UnknownProduct: When name not in self.product_repository.products evaluates to true.
            app.ProductUnavailable: When name not in pinned.release.artifacts evaluates to true.
        """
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
        """Sample release service.

        Args:
            reader (Any): Reader.
            name (Any): Name that identifies the requested item.

        Returns:
            Any: Sample result for ReleaseService.

        Raises:
            None.
        """
        return _rows(reader.sample(name))

    @stage(logger, "releases.prune")
    def prune(self):
        """Reclaim unreferenced artifact versions before a batch begins.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        self.warehouse.prune()

    @stage(logger, "releases.build")
    def build(self, products):
        """Stage the requested products against the latest committed release.

        Args:
            products (Iterable[str]): Product names or definitions involved in the operation.

        Returns:
            Candidate: Build result for ReleaseService.

        Raises:
            None.
        """
        return self.warehouse.build(self.warehouse.active(), products)

    @stage(logger, "releases.publish")
    def publish(self, candidate, replay=None):
        """Commit the verified candidate and any associated replay record.

        Args:
            candidate (Candidate): Staged product versions awaiting publication.
            replay (Any): Replay information to commit with the release.

        Returns:
            Release: Publish result for ReleaseService.

        Raises:
            None.
        """
        if replay:
            return self.warehouse.publish(candidate, replay=replay)
        return self.warehouse.publish(candidate)

    @contextmanager
    def claim(self, body: RefreshCommand):
        """Reserve the principal’s replay key and release it when the operation finishes.

        Args:
            body (RefreshCommand): Payload supplied by the caller.

        Returns:
            Iterator: Values yielded during claim.

        Raises:
            app.AccessDenied: When identity is None evaluates to true.
            app.ReplayInProgress: When key in warehouse.refresh_claims evaluates to true.
            app.ReplayMismatch: When stored and stored.request_hash != payload evaluates to true.
        """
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
        """Reserve a refresh slot and keep cleanup outside concurrent builds.

        Args:
            body (RefreshCommand): Payload supplied by the caller.

        Returns:
            Iterator: Values yielded during admit.

        Raises:
            app.InvalidProducts: When unknown evaluates to true.
            app.RefreshBusy: The operation reports refresh busy.
            app.ReleaseChanged: When the underlying operation raises StaleRelease.
            app.RefreshFailed: When the underlying operation raises (ContractError, PublicationError).
        """
        with self.step(logger.name, "refresh"):
            unknown = sorted(set(body.products) - self.product_repository.products.keys())
            if unknown:
                raise ExceptionDependency.create(app.InvalidProducts)
            owner = self.warehouse
            requested = frozenset(body.products)
            admitted = False
            try:
                with owner.admission_lock:
                    active = owner.active_refreshes
                    if owner.batch_full or any(
                        not requested or not other or requested & other for other in active
                    ):
                        raise ExceptionDependency.create(app.RefreshBusy)
                    self.builds.take()
                    # Drain each pair before pruning. Staged artifacts are invisible to readers.
                    if not active:
                        self.prune()
                    active.add(requested)
                    admitted = True
                    owner.batch_full = len(active) == 2
                logger.info("refresh requested=%s", sorted(requested))
                yield
            except StaleRelease as error:
                logger.warning("Stale refresh")
                raise ExceptionDependency.create(app.ReleaseChanged) from error
            except (ContractError, PublicationError) as error:
                logger.error("Refresh failed error=%s", type(error).__name__)
                raise ExceptionDependency.create(app.RefreshFailed) from error
            finally:
                if admitted:
                    with owner.admission_lock:
                        active.remove(requested)
                        if not active:
                            owner.batch_full = False
