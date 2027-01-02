"""Local warehouse, verified artifact catalog, and atomic release coordinator.

Create one Warehouse per database. Build against the active release, publish the verified candidate and use a pinned reader for consistent queries.

Class:
    Warehouse: Coordinate verified product builds and atomic releases for one DuckDB file.

Method:
    None.

Var:
    stage (Callable): Decorator that records start, completion and failure events.
    logger (Logger): Logger for events emitted by this module.

Example:
    >>> from services.warehouse import Warehouse
    >>> from inspect import signature
    >>> "base" in signature(Warehouse.build).parameters
    True
"""

import gc
import json
import logging
import os
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from math import isfinite
from threading import Lock
from time import monotonic
from uuid import uuid4
from weakref import WeakKeyDictionary

from constants.model import Model
from dependencies.exception import ExceptionDependency
from dependencies.repository import RepositoryBinding, RepositoryDependency
from dependencies.utility import UtilityDependency
from exceptions.warehouse import PublicationError, StaleRelease
from services.abstraction import IService
from services.verification import has_current_evidence, verify

stage = UtilityDependency("stage").get()


logger = logging.getLogger("warehouse")


class Warehouse(IService):
    """Coordinate verified product builds and atomic releases for one DuckDB file.

    Attributes:
        path (Any): Location of the target resource.
        repository_factory (RepositoryFactory | None): Factory selecting repository implementations for this owner.
        product_binding (RepositoryBinding): Request-aware binding for the product repository.
        publish_lock (Lock): Excludes publication and cleanup while readers acquire their pins.
        refresh_claims (set): Keys reserved by outstanding refresh requests.
        claim_lock (Lock): Lock protecting in-flight idempotency claims.
        admission_lock (Lock): Lock protecting refresh slots across application instances.
        active_refreshes (set): Target sets currently building against the warehouse.
        batch_full (bool): Whether new work must wait for the current pair to drain.
        scale (float): TPC-H data generation scale factor.
        pins (WeakKeyDictionary): Live readers mapped to the artifact versions protected from pruning.
        storage (Any): Backend responsible for reading and writing data.
        source (Any): Source snapshot or input from which records are derived.
        product_repository (ProductRepository): Repository containing product definitions and materialization queries.
        products (Mapping): Product names or definitions involved in the operation.
        candidates (CandidateRepository): Injected candidate repository.
        releases (ReleaseRepository): Injected release repository.

    Methods:
        close() (None): Call once no other thread is using the warehouse, and never after an interrupt.
        connection() (DuckDBPyConnection): Open a cursor scoped to the current unit of work.
        checkpoint() (None): Flush the write-ahead log after requests have drained.
        active() (Release): Read the current published manifest through a dedicated database cursor.
        replay(key) (StoredReplay | None): Look up a committed refresh for the supplied scope hash.
        reader() (Reader): Pin the current manifest under the publication lock before allowing cleanup.
        build(base, refresh, *, log=...) (Candidate): Build dependency levels in parallel where possible and stage a complete candidate.
        publish(candidate, *, replay=None) (Release): Check the base release and artifact evidence before atomically advancing the active pointer.
        prune() (int): Drop every artifact version that neither the active release nor a live reader holds.

    Example:
        >>> from services.warehouse import Warehouse
        >>> from inspect import signature
        >>> "base" in signature(Warehouse.build).parameters
        True
    """

    def __init__(self, path, scale, *, repository_factory=None):
        """Initialize Warehouse with path, scale, repository_factory.

        Args:
            path (str | Path): Location of the target resource.
            scale (float): TPC-H data generation scale factor.
            repository_factory (RepositoryFactory | None): Factory selecting repository implementations for this owner.

        Returns:
            None.

        Raises:
            ValueError: TPC-H scale must be finite and positive. A database path is required.
        """
        if not isfinite(scale) or scale <= 0:
            raise ValueError("TPC-H scale must be finite and positive")
        self.path = os.fspath(path)  # str() would turn a missing setting into a database named "None"
        if (
            not self.path
        ):  # DuckDB would keep everything in memory, and every release would be gone at exit
            raise ValueError("A database path is required")
        self.repository_factory = repository_factory
        self.product_binding = RepositoryBinding(Model.PRODUCT, self.repository_factory)
        self._candidates = RepositoryBinding(Model.CANDIDATE, self.repository_factory)
        self._releases = RepositoryBinding(Model.RELEASE, self.repository_factory)
        self.publish_lock = Lock()
        self._publication_gate = Lock()
        self._pin_lock = Lock()
        self._pinning = 0
        # Readers' copy of the active release. Anything that moves the active pointer must clear it under publish_lock.
        self._current = None
        self.refresh_claims = set()
        self.claim_lock = Lock()
        self.admission_lock = Lock()
        self.active_refreshes = set()
        self.batch_full = False
        self.scale = scale
        self.pins = WeakKeyDictionary()  # live reader -> the artifacts prune must keep
        # Held until close(): DuckDB's file lock keeps every other process out of the database.
        self.storage = RepositoryDependency("database").resolve(self.repository_factory, path=self.path)
        try:
            self.source = self._initialize()
        except BaseException:
            self.storage.close()
            raise

    @property
    def product_repository(self):
        """Resolve product definitions through the current repository binding.

        Args:
            None.

        Returns:
            ProductRepository: Product repository result for Warehouse.

        Raises:
            None.
        """
        return self.product_binding.get()

    @property
    def products(self):
        """Return the product definitions used to plan the dependency graph.

        Args:
            None.

        Returns:
            Mapping: Product repository products returned to the caller.

        Raises:
            None.
        """
        return self.product_repository.products

    @property
    def candidates(self):
        """Resolve the repository that records staged artifacts.

        Args:
            None.

        Returns:
            CandidateRepository: Candidates result for Warehouse.

        Raises:
            None.
        """
        return self._candidates.get()

    @property
    def releases(self):
        """Resolve the repository that stores published release manifests.

        Args:
            None.

        Returns:
            ReleaseRepository: Releases result for Warehouse.

        Raises:
            None.
        """
        return self._releases.get()

    def close(self):
        """Call once no other thread is using the warehouse, and never after an interrupt.

        A statement that is still running may never return.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        self.storage.close()

    def connection(self):
        """Open a cursor scoped to the current unit of work.

        Args:
            None.

        Returns:
            DuckDBPyConnection: Connection result for Warehouse.

        Raises:
            None.
        """
        return self.storage.connection()

    @stage(logger, "checkpoint")
    def checkpoint(self):
        """Flush the write-ahead log after requests have drained.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        self.storage.checkpoint()

    @stage(logger, "initialize")
    def _initialize(self):
        """Reuse a matching source snapshot or generate a new TPC-H database.

        Args:
            None.

        Returns:
            str: Initialize result for Warehouse.

        Raises:
            None.
        """
        return self.storage.initialize(self.scale)

    @stage(logger, "active")
    def active(self):
        """Read the current published manifest through a dedicated database cursor.

        Args:
            None.

        Returns:
            Release: Active result for Warehouse.

        Raises:
            None.
        """
        with self.connection() as connection:
            return self.releases.active(connection)

    def replay(self, key):
        """Look up a committed refresh for the supplied scope hash.

        Args:
            key (Any): Lookup key for the requested entry.

        Returns:
            StoredReplay | None: Replay result for Warehouse.

        Raises:
            None.
        """
        with self.storage.connection() as connection:
            return self.releases.replay(connection, key)

    @stage(logger, "reader")
    def reader(self):
        # Under the lock so prune cannot run between reading the release and pinning it.
        """Pin the current manifest under the publication lock before allowing cleanup.

        Args:
            None.

        Returns:
            Reader: Reader returned to the caller.

        Raises:
            PublicationError: No verified release is available.
        """
        # Overlapping readers can resolve the manifest on independent cursors.
        # The first one acquires the publication lock and the last one releases
        # it. A writer holds the entry gate while this group drains, so a stream
        # of new reads cannot indefinitely extend the group ahead of the writer.
        with self._publication_gate, self._pin_lock:
            if self._pinning == 0:
                self.publish_lock.acquire()
            self._pinning += 1
        try:
            release = self._current or self.active()
            if release.id is None:
                raise ExceptionDependency.create(PublicationError, "No verified release is available")
            self._current = release
            reader = RepositoryDependency("reader").resolve(
                self.repository_factory, warehouse=self.storage, release=release
            )
            with self._pin_lock:
                self.pins[reader] = release.artifacts
            return reader
        finally:
            with self._pin_lock:
                self._pinning -= 1
                if self._pinning == 0:
                    self.publish_lock.release()

    @stage(logger, "build")
    def build(self, base, refresh, *, log=logger.info):
        """Build dependency levels in parallel where possible and stage a complete candidate.

        Args:
            base (Release): Published snapshot used to plan the build.
            refresh (Iterable[str]): Product names explicitly requested for rebuilding.
            log (Callable): Callback for reporting progress.

        Returns:
            Candidate: Candidate manifest staged against the supplied base release.

        Raises:
            ValueError: Unknown products: sorted(refresh - self.products.keys()).
        """
        dependency_levels = UtilityDependency("dependency_levels").get()
        levels = list(dependency_levels(self.products))
        refresh = set(refresh)
        if refresh - self.products.keys():
            raise ValueError(f"Unknown products: {sorted(refresh - self.products.keys())}")
        manifest = {name: base.artifacts.get(name) for name in self.products}
        with self.connection() as connection:
            evidence = self._artifact_catalog(connection, manifest)
        rebuilt = set()
        with ThreadPoolExecutor(max_workers=2) as pool:
            for level in levels:
                pending = {}
                for name in level:
                    product = self.products[name]
                    needs_rebuild = not self._has_current_evidence(
                        name, evidence.get(manifest.get(name))
                    )
                    if needs_rebuild or name in refresh or rebuilt.intersection(product.dependencies):
                        inputs = {dep: manifest[dep] for dep in product.dependencies}
                        pending[name] = pool.submit(
                            copy_context().run, self._build_product, name, inputs, log
                        )
                    else:
                        logger.info("REUSED %s %s", name, manifest[name])
                for name, future in pending.items():
                    manifest[name] = future.result()
                    rebuilt.add(name)
        logger.info(
            "base=%s rebuilt=%s reused=%s",
            base.id,
            sorted(rebuilt),
            sorted(self.products.keys() - rebuilt),
        )
        return self.candidates.stage(base.id, manifest)

    @stage(logger, "build_product")
    def _build_product(self, name, inputs, log):
        """Materialize one product and commit its verification evidence in the same transaction.

        Args:
            name (Any): Name that identifies the requested item.
            inputs (Mapping): Inputs required by the operation.
            log (Callable): Callback for reporting progress.

        Returns:
            str: Artifact returned to the caller.

        Raises:
            None.
        """
        product = self.products[name]
        artifact = "artifact_" + uuid4().hex
        with self.storage.write() as connection:
            log(f"START {monotonic():.3f} {product.owner}: {name}")
            self.product_repository.materialize(connection, product, artifact, inputs)
            checks = self._verify(connection, name, artifact)
            self.candidates.record(
                connection,
                artifact,
                name,
                self.source,
                product.contract,
                inputs,
                checks,
            )
        log(f"VERIFIED {monotonic():.3f} {name} {artifact} ({checks['rows']:,} rows)")
        return artifact

    def _verify(self, connection, name, artifact):
        """Verify warehouse.

        Args:
            connection (Connection): Open database connection for this unit of work.
            name (Any): Name that identifies the requested item.
            artifact (str): Physical table holding a product version.

        Returns:
            dict: Verify result for Warehouse.

        Raises:
            None.
        """
        return verify(self.product_repository, connection, name, artifact)

    def _artifact_catalog(self, connection, manifest):
        """Return artifact catalog for Warehouse.

        Args:
            connection (Connection): Open database connection for this unit of work.
            manifest (Mapping): Mapping from product names to artifact tables.

        Returns:
            dict: Artifact catalog result for Warehouse.

        Raises:
            None.
        """
        return self.candidates.artifact_catalog(connection, manifest)

    def _has_current_evidence(self, name, row):
        """Return has current evidence for Warehouse.

        Args:
            name (Any): Name that identifies the requested item.
            row (Any): Row.

        Returns:
            bool: Whether the has current evidence check succeeds.

        Raises:
            None.
        """
        return has_current_evidence(self.source, name, row, self.products)

    @stage(logger, "publish")
    def publish(self, candidate, *, replay=None):
        """Check the base release and artifact evidence before atomically advancing the active pointer.

        Args:
            candidate (Candidate): Staged product versions awaiting publication.
            replay (Any): Replay information to commit with the release.

        Returns:
            Release: Committed release with its new identifier.

        Raises:
            StaleRelease: Base candidate.base id was superseded by current.
            PublicationError: Release must contain exactly the declared products. Name: matching verification evidence or artifact is missing. Name: artifact inputs differ from release manifest.
        """
        manifest = dict(candidate.artifacts)
        release_id = uuid4().hex
        with self._publication_gate, self.publish_lock, self.storage.write() as connection:
            self._current = None  # no reader can refill it until the commit or rollback releases the lock
            current = self.releases.current_id(connection)
            if current != candidate.base_id:
                raise ExceptionDependency.create(
                    StaleRelease, f"base {candidate.base_id} was superseded by {current}"
                )
            if manifest.keys() != self.products.keys():
                raise ExceptionDependency.create(
                    PublicationError, "Release must contain exactly the declared products"
                )
            evidence = self._artifact_catalog(connection, manifest)
            for name, product in self.products.items():
                inputs = {dep: manifest[dep] for dep in product.dependencies}
                row = evidence.get(manifest[name])
                if not self._has_current_evidence(name, row):
                    raise ExceptionDependency.create(
                        PublicationError,
                        f"{name}: matching verification evidence or artifact is missing",
                    )
                if row[3] is None or json.loads(row[3]) != inputs:
                    raise ExceptionDependency.create(
                        PublicationError, f"{name}: artifact inputs differ from release manifest"
                    )
            release = self.releases.publish(connection, release_id, manifest)
            if replay:
                self.releases.save_refresh(connection, replay, release)
        logger.info("PUBLISHED %s replacing %s", release_id, candidate.base_id)
        return release

    @stage(logger, "prune")
    def prune(self):
        """Drop every artifact version that neither the active release nor a live reader holds.

        Call it while no build is running and no candidate waits to publish: theirs are dropped too.

        Args:
            None.

        Returns:
            int: Prune result for Warehouse.

        Raises:
            None.
        """
        gc.collect()  # a reader whose request failed stays pinned, inside its own traceback, until this runs
        with self._publication_gate, self.publish_lock, self.storage.write() as connection:
            tables = self.releases.artifact_tables(connection)
            active = self.active()
            keep = {
                artifact
                for held in [active.artifacts, *self.pins.values()]
                for artifact in held.values()
            }
            unreachable = [table for table in tables if table not in keep]
            self.releases.retire(connection, unreachable, active)
        logger.info("PRUNED %d unreachable artifact versions", len(unreachable))
        return len(unreachable)
