"""Local warehouse, verified artifact catalog, and atomic release coordinator."""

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
    def __init__(self, path, scale, *, repository_factory=None):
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
        self.refresh_claims = set()
        self.claim_lock = Lock()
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
        return self.product_binding.get()

    @property
    def products(self):
        return self.product_repository.products

    @property
    def candidates(self):
        return self._candidates.get()

    @property
    def releases(self):
        return self._releases.get()

    def close(self):
        """Call once no other thread is using the warehouse, and never after an interrupt.

        A statement that is still running may never return.
        """
        self.storage.close()

    def connection(self):
        return self.storage.connection()

    @stage(logger, "checkpoint")
    def checkpoint(self):
        """Flush the write-ahead log after requests have drained."""
        self.storage.checkpoint()

    @stage(logger, "initialize")
    def _initialize(self):
        return self.storage.initialize(self.scale)

    @stage(logger, "active")
    def active(self):
        with self.connection() as connection:
            return self.releases.active(connection)

    def replay(self, key):
        with self.storage.connection() as connection:
            return self.releases.replay(connection, key)

    @stage(logger, "reader")
    def reader(self):
        # Under the lock so prune cannot run between reading the release and pinning it.
        with self.publish_lock:
            release = self.active()
            if release.id is None:
                raise ExceptionDependency.create(PublicationError, "No verified release is available")
            reader = RepositoryDependency("reader").resolve(
                self.repository_factory, warehouse=self.storage, release=release
            )
            self.pins[reader] = release.artifacts
        return reader

    @stage(logger, "build")
    def build(self, base, refresh, *, log=logger.info):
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
        return verify(self.product_repository, connection, name, artifact)

    def _artifact_catalog(self, connection, manifest):
        return self.candidates.artifact_catalog(connection, manifest)

    def _has_current_evidence(self, name, row):
        return has_current_evidence(self.source, name, row, self.products)

    @stage(logger, "publish")
    def publish(self, candidate, *, replay=None):
        manifest = dict(candidate.artifacts)
        release_id = uuid4().hex
        with self.publish_lock, self.storage.write() as connection:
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
        """
        gc.collect()  # a reader whose request failed stays pinned, inside its own traceback, until this runs
        with self.publish_lock, self.storage.write() as connection:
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
