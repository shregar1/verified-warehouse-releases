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

import duckdb

from abstractions.abstraction import ILayer
from constants.model import Model
from dependencies.repository import RepositoryBinding
from exceptions.warehouse import PublicationError, StaleRelease
from migrations.records import PRODUCT_FIELDS
from migrations.warehouse import initialize
from repositories.warehouse.reader import Reader
from services.verification import has_current_evidence, verify
from utilities.database.duckdb import transaction
from utilities.tracing import stage
from utilities.warehouse.plan import dependency_levels

logger = logging.getLogger("warehouse")



class Warehouse(ILayer):
    def __init__(self, path, scale, *, repository_factory=None):
        if not isfinite(scale) or scale <= 0:
            raise ValueError("TPC-H scale must be finite and positive")
        self.path = os.fspath(path)  # str() would turn a missing setting into a database named "None"
        if not self.path:  # DuckDB would keep everything in memory, and every release would be gone at exit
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
        self.database = duckdb.connect(self.path, config={"threads": 2})
        self.source = self._initialize()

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
        self.database.close()

    def connection(self):
        return self.database.cursor()

    @stage(logger, "checkpoint")
    def checkpoint(self):
        """Flush the write-ahead log after requests have drained."""
        with self.connection() as connection:
            connection.execute("CHECKPOINT")

    @stage(logger, "initialize")
    def _initialize(self):
        with self.connection() as connection, transaction(connection):
            return initialize(connection, self.scale)

    @stage(logger, "active")
    def active(self):
        with self.connection() as connection:
            return self.releases.active(connection)

    @stage(logger, "reader")
    def reader(self):
        # Under the lock so prune cannot run between reading the release and pinning it.
        with self.publish_lock:
            release = self.active()
            if release.id is None:
                raise PublicationError("No verified release is available")
            reader = Reader(self, release)
            self.pins[reader] = release.artifacts
        return reader

    @stage(logger, "build")
    def build(self, base, refresh, *, log=logger.info):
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
                    needs_rebuild = not self._has_current_evidence(name, evidence.get(manifest.get(name)))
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
            "base=%s rebuilt=%s reused=%s", base.id, sorted(rebuilt), sorted(self.products.keys() - rebuilt)
        )
        return self.candidates.stage(base.id, manifest)

    @stage(logger, "build_product")
    def _build_product(self, name, inputs, log):
        product = self.products[name]
        artifact = "artifact_" + uuid4().hex
        with self.connection() as connection, transaction(connection):
            log(f"START {monotonic():.3f} {product.owner}: {name}")
            sql = product.sql.format_map(inputs)
            connection.execute(f"CREATE TABLE {artifact} AS SELECT *, {PRODUCT_FIELDS} FROM ({sql})")
            checks = self._verify(connection, name, artifact)
            self.candidates.record(connection, artifact, name, self.source, product.contract, inputs, checks)
        log(f"VERIFIED {monotonic():.3f} {name} {artifact} ({checks['rows']:,} rows)")
        return artifact

    def _verify(self, connection, name, artifact):
        return verify(connection, name, artifact, self.products)

    def _artifact_catalog(self, connection, manifest):
        return self.candidates.artifact_catalog(connection, manifest)

    def _has_current_evidence(self, name, row):
        return has_current_evidence(self.source, name, row, self.products)

    @stage(logger, "publish")
    def publish(self, candidate, *, replay=None):
        manifest = dict(candidate.artifacts)
        release_id = uuid4().hex
        with self.publish_lock, self.connection() as connection, transaction(connection):
            current = self.releases.current_id(connection)
            if current != candidate.base_id:
                raise StaleRelease(f"base {candidate.base_id} was superseded by {current}")
            if manifest.keys() != self.products.keys():
                raise PublicationError("Release must contain exactly the declared products")
            evidence = self._artifact_catalog(connection, manifest)
            for name, product in self.products.items():
                inputs = {dep: manifest[dep] for dep in product.dependencies}
                row = evidence.get(manifest[name])
                if not self._has_current_evidence(name, row):
                    raise PublicationError(f"{name}: matching verification evidence or artifact is missing")
                if row[3] is None or json.loads(row[3]) != inputs:
                    raise PublicationError(f"{name}: artifact inputs differ from release manifest")
            release = self.releases.publish(connection, release_id, manifest)
            if replay:
                self.releases.save_refresh(connection, *replay, release)
        logger.info("PUBLISHED %s replacing %s", release_id, candidate.base_id)
        return release

    @stage(logger, "prune")
    def prune(self):
        """Drop every artifact version that neither the active release nor a live reader holds.

        Call it while no build is running and no candidate waits to publish: theirs are dropped too.
        """
        gc.collect()  # a reader whose request failed stays pinned, inside its own traceback, until this runs
        with self.publish_lock, self.connection() as connection, transaction(connection):
            tables = self.releases.artifact_tables(connection)
            active = self.active()
            keep = {
                artifact for held in [active.artifacts, *self.pins.values()] for artifact in held.values()
            }
            unreachable = [table for table in tables if table not in keep]
            self.releases.retire(connection, unreachable, active)
        logger.info("PRUNED %d unreachable artifact versions", len(unreachable))
        return len(unreachable)
