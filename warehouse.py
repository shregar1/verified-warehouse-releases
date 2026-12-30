"""Local warehouse, verified artifact catalog, and atomic release coordinator."""

import gc
import json
import logging
import os
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from contextvars import copy_context
from dataclasses import dataclass
from math import isfinite
from threading import Lock
from time import monotonic
from types import MappingProxyType
from uuid import uuid4
from weakref import WeakKeyDictionary

import duckdb

from products import PRODUCTS, dependency_levels
from tracing import stage

logger = logging.getLogger(__name__)


class ContractError(RuntimeError):
    pass


class PublicationError(RuntimeError):
    pass


class StaleRelease(PublicationError):
    pass


@contextmanager
def transaction(connection):
    last = "ROLLBACK"
    try:
        connection.execute("BEGIN")
        yield
        last = "COMMIT"
    finally:
        try:
            connection.execute(last)
        except BaseException:
            # DuckDB can now serve rows it never stored, and corrupt the file when it closes. The file and its log are
            # still sound, so leave without closing. An interrupt counts too: it can hide the failure, and a pending
            # one is raised on entering the next function, so the exit has to stay in this finally.
            try:
                logger.critical("%s failed; exiting with status 70 so the next start recovers", last, exc_info=True)
            finally:
                os._exit(70)


@dataclass(frozen=True)
class Release:
    id: str | None
    artifacts: MappingProxyType


@dataclass(frozen=True)
class Candidate:
    base_id: str | None
    artifacts: MappingProxyType


class Reader:
    def __init__(self, warehouse, release):
        self.warehouse = warehouse
        self.release = release

    def count(self, product):
        return self._read(product, "SELECT count(*) FROM {}")[0][0]

    def sample(self, product):
        return self._read(product, "SELECT * FROM {} ORDER BY ALL LIMIT 3")

    @stage(logger, "read")
    def _read(self, product, query):
        table = self.release.artifacts[product]
        with self.warehouse.connection() as connection:
            return connection.execute(query.format(table)).fetchall()


class Warehouse:
    def __init__(self, path, scale):
        if not isfinite(scale) or scale <= 0:
            raise ValueError("TPC-H scale must be finite and positive")
        self.path = os.fspath(path)  # str() would turn a missing setting into a database named "None"
        if not self.path:  # DuckDB would keep everything in memory, and every release would be gone at exit
            raise ValueError("A database path is required")
        self.publish_lock = Lock()
        self.scale = scale
        self.pins = WeakKeyDictionary()  # live reader -> the artifacts prune must keep
        # Held until close(): DuckDB's file lock keeps every other process out of the database.
        self.database = duckdb.connect(self.path, config={"threads": 2})
        self.source = self._initialize()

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
            connection.execute("""
                CREATE TABLE IF NOT EXISTS source_snapshot (id VARCHAR PRIMARY KEY, scale DOUBLE);
                CREATE TABLE IF NOT EXISTS verified_artifact (
                    id VARCHAR PRIMARY KEY, product VARCHAR, source VARCHAR, contract INTEGER,
                    inputs JSON, checks JSON
                );
                CREATE TABLE IF NOT EXISTS release (id VARCHAR PRIMARY KEY, artifacts JSON);
                CREATE TABLE IF NOT EXISTS active_release (slot INTEGER PRIMARY KEY, id VARCHAR);
                INSERT INTO active_release VALUES (1, NULL) ON CONFLICT DO NOTHING;
            """)
            existing = connection.execute("SELECT id, scale FROM source_snapshot").fetchone()
            if existing:
                if existing[1] != self.scale:
                    raise ValueError(f"Existing data uses scale {existing[1]}; use that scale or a different database")
                return existing[0]
            connection.install_extension("tpch")
            connection.execute("LOAD tpch")
            connection.execute("CALL dbgen(sf = ?)", [self.scale])
            source = uuid4().hex
            connection.execute("INSERT INTO source_snapshot VALUES (?, ?)", [source, self.scale])
            return source

    @stage(logger, "active")
    def active(self):
        with self.connection() as connection:
            release_id, manifest = connection.execute("""
                SELECT a.id, r.artifacts FROM active_release a
                LEFT JOIN release r ON a.id = r.id WHERE a.slot = 1
            """).fetchone()
        return Release(release_id, MappingProxyType(json.loads(manifest) if manifest else {}))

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
        levels = list(dependency_levels())
        refresh = set(refresh)
        if refresh - PRODUCTS.keys():
            raise ValueError(f"Unknown products: {sorted(refresh - PRODUCTS.keys())}")
        manifest = {name: base.artifacts.get(name) for name in PRODUCTS}
        with self.connection() as connection:
            catalog = self._artifact_catalog(connection, manifest)
        rebuilt = set()
        with ThreadPoolExecutor(max_workers=2) as pool:
            for level in levels:
                pending = {}
                for name in level:
                    product = PRODUCTS[name]
                    needs_rebuild = not self._has_current_evidence(name, catalog.get(manifest.get(name)))
                    if needs_rebuild or name in refresh or rebuilt.intersection(product.dependencies):
                        inputs = {dep: manifest[dep] for dep in product.dependencies}
                        pending[name] = pool.submit(copy_context().run, self._build_product, name, inputs, log)
                    else:
                        logger.info("REUSED %s %s", name, manifest[name])
                for name, future in pending.items():
                    manifest[name] = future.result()
                    rebuilt.add(name)
        logger.info("base=%s rebuilt=%s reused=%s", base.id, sorted(rebuilt), sorted(PRODUCTS.keys() - rebuilt))
        return Candidate(base.id, MappingProxyType(manifest))

    @stage(logger, "build_product")
    def _build_product(self, name, inputs, log):
        product = PRODUCTS[name]
        artifact = "artifact_" + uuid4().hex
        with self.connection() as connection, transaction(connection):
            log(f"START {monotonic():.3f} {product.owner}: {name}")
            sql = product.sql.format_map(inputs)
            connection.execute(f"CREATE TABLE {artifact} AS {sql}")
            checks = self._verify(connection, name, artifact)
            connection.execute(
                "INSERT INTO verified_artifact VALUES (?, ?, ?, ?, ?, ?)",
                [artifact, name, self.source, product.contract, json.dumps(inputs), json.dumps(checks)],
            )
        log(f"VERIFIED {monotonic():.3f} {name} {artifact} ({checks['rows']:,} rows)")
        return artifact

    @stage(logger, "verify")
    def _verify(self, connection, name, artifact):
        product = PRODUCTS[name]
        connection.execute(f"CREATE TEMP TABLE raw_reference AS {product.reference}")

        def schema(table):
            return [row[:2] for row in connection.execute(f"DESCRIBE {table}").fetchall()]

        if schema(artifact) != schema("raw_reference"):
            raise ContractError(f"{name}: schema mismatch")
        grain = ", ".join(product.grain)
        has_null = " OR ".join(f"{column} IS NULL" for column in product.grain)
        if connection.execute(f"""
            SELECT 1 FROM {artifact} GROUP BY {grain}
            HAVING count(*) > 1 OR {has_null} LIMIT 1
        """).fetchone():
            raise ContractError(f"{name}: duplicate or null grain")
        if connection.execute(f"""
            (SELECT * FROM {artifact} EXCEPT ALL SELECT * FROM raw_reference)
            UNION ALL
            (SELECT * FROM raw_reference EXCEPT ALL SELECT * FROM {artifact})
            LIMIT 1
        """).fetchone():
            raise ContractError(f"{name}: raw-source reconciliation failed")
        rows = connection.execute(f"SELECT count(*) FROM {artifact}").fetchone()[0]
        return {"rows": rows, "schema": True, "grain": True, "reconciled": True}

    def _artifact_catalog(self, connection, manifest):
        rows = connection.execute("""
            SELECT a.id, a.product, a.source, a.contract, a.inputs, a.checks
            FROM verified_artifact a
            JOIN duckdb_tables() t ON a.id = t.table_name
            WHERE t.database_name = current_database() AND t.schema_name = 'main'
              AND a.id IN (SELECT unnest(?::VARCHAR[]))
        """, [list(manifest.values())]).fetchall()
        return {row[0]: row[1:] for row in rows}

    def _has_current_evidence(self, name, row):
        if row is None or row[:3] != (name, self.source, PRODUCTS[name].contract):
            return False
        checks = json.loads(row[4]) if row[4] is not None else None
        return isinstance(checks, dict) and all(
            checks.get(check) is True for check in ("schema", "grain", "reconciled")
        )

    @stage(logger, "publish")
    def publish(self, candidate):
        manifest = dict(candidate.artifacts)
        release_id = uuid4().hex
        with self.publish_lock, self.connection() as connection, transaction(connection):
            current = connection.execute("SELECT id FROM active_release WHERE slot = 1").fetchone()[0]
            if current != candidate.base_id:
                raise StaleRelease(f"base {candidate.base_id} was superseded by {current}")
            if manifest.keys() != PRODUCTS.keys():
                raise PublicationError("Release must contain exactly the declared products")
            catalog = self._artifact_catalog(connection, manifest)
            for name, product in PRODUCTS.items():
                inputs = {dep: manifest[dep] for dep in product.dependencies}
                row = catalog.get(manifest[name])
                if not self._has_current_evidence(name, row):
                    raise PublicationError(f"{name}: matching verification evidence or artifact is missing")
                if row[3] is None or json.loads(row[3]) != inputs:
                    raise PublicationError(f"{name}: artifact inputs differ from release manifest")
            connection.execute("INSERT INTO release VALUES (?, ?)", [release_id, json.dumps(manifest)])
            connection.execute("UPDATE active_release SET id = ? WHERE slot = 1", [release_id])
        logger.info("PUBLISHED %s replacing %s", release_id, candidate.base_id)
        return Release(release_id, MappingProxyType(manifest))

    @stage(logger, "prune")
    def prune(self):
        """Drop every artifact version that neither the active release nor a live reader holds.

        Call it while no build is running and no candidate waits to publish: theirs are dropped too.
        """
        gc.collect()  # a reader whose request failed stays pinned, inside its own traceback, until this runs
        with self.publish_lock, self.connection() as connection, transaction(connection):
            tables = [table for table, in connection.execute("""
                SELECT table_name FROM duckdb_tables()
                WHERE database_name = current_database() AND schema_name = 'main'
                  AND regexp_full_match(table_name, 'artifact_[0-9a-f]{32}')
            """).fetchall()]
            active = self.active()
            keep = {artifact for held in [active.artifacts, *self.pins.values()] for artifact in held.values()}
            unreachable = [table for table in tables if table not in keep]
            for table in unreachable:
                connection.execute(f"DROP TABLE {table}")
            connection.execute("DELETE FROM verified_artifact WHERE id IN (SELECT unnest(?::VARCHAR[]))", [unreachable])
            connection.execute("DELETE FROM release WHERE id IS DISTINCT FROM ?", [active.id])
        logger.info("PRUNED %d unreachable artifact versions", len(unreachable))
        return len(unreachable)
