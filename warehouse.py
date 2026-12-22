"""Local warehouse, verified artifact catalog, and atomic release coordinator."""

import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from threading import Lock
from time import monotonic
from types import MappingProxyType
from uuid import uuid4

import duckdb

from products import PRODUCTS, dependency_levels


class ContractError(RuntimeError):
    pass


class PublicationError(RuntimeError):
    pass


class StaleRelease(PublicationError):
    pass


class BuildInterrupted(RuntimeError):
    pass


@contextmanager
def transaction(connection):
    connection.execute("BEGIN")
    try:
        yield
        connection.execute("COMMIT")
    except BaseException:
        connection.execute("ROLLBACK")
        raise


@dataclass(frozen=True)
class Release:
    id: str | None
    artifacts: MappingProxyType


class Reader:
    def __init__(self, warehouse, release):
        self.warehouse = warehouse
        self.release = release

    def count(self, product):
        return self._read(product, "SELECT count(*) FROM {}")[0][0]

    def sample(self, product):
        order = ", ".join(PRODUCTS[product].grain)
        return self._read(product, "SELECT * FROM {} ORDER BY " + order + " LIMIT 3")

    def _read(self, product, query):
        table = self.release.artifacts[product]
        with self.warehouse.connection() as connection:
            return connection.execute(query.format(table)).fetchall()


class Warehouse:
    def __init__(self, path, scale):
        self.path = str(path)
        self.publish_lock = Lock()
        self.scale = scale
        with self.connection() as connection:
            connection.install_extension("tpch")
        self.source = self._initialize()

    def connection(self):
        return duckdb.connect(self.path, config={"threads": 2})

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
                    raise ValueError(f"Existing data uses scale {existing[1]}; choose a different database")
                return existing[0]
            connection.execute("LOAD tpch")
            connection.execute("CALL dbgen(sf = ?)", [self.scale])
            source = uuid4().hex
            connection.execute("INSERT INTO source_snapshot VALUES (?, ?)", [source, self.scale])
            return source

    def active(self):
        with self.connection() as connection:
            release_id, manifest = connection.execute("""
                SELECT a.id, r.artifacts FROM active_release a
                LEFT JOIN release r ON a.id = r.id WHERE a.slot = 1
            """).fetchone()
        return Release(release_id, MappingProxyType(json.loads(manifest) if manifest else {}))

    def reader(self):
        release = self.active()
        if release.id is None:
            raise PublicationError("No verified release is available")
        return Reader(self, release)

    def build(self, base, refresh, *, log=print, fault=None, interrupt_after=None):
        levels = list(dependency_levels())
        refresh = set(refresh)
        if refresh - PRODUCTS.keys():
            raise ValueError(f"Unknown products: {sorted(refresh - PRODUCTS.keys())}")
        manifest = dict(base.artifacts)
        rebuilt = set()
        with ThreadPoolExecutor(max_workers=2) as pool:
            for level in levels:
                pending = {}
                for name in level:
                    product = PRODUCTS[name]
                    if name not in manifest or name in refresh or rebuilt.intersection(product.dependencies):
                        inputs = {dep: manifest[dep] for dep in product.dependencies}
                        pending[name] = pool.submit(self._build_product, name, inputs, log, fault == name)
                for name, future in pending.items():
                    manifest[name] = future.result()
                    rebuilt.add(name)
                    if name == interrupt_after:
                        raise BuildInterrupted(f"Stopped after verifying {name}")
        return manifest

    def _build_product(self, name, inputs, log, corrupt):
        product = PRODUCTS[name]
        artifact = "artifact_" + uuid4().hex
        with self.connection() as connection, transaction(connection):
            log(f"START {monotonic():.3f} {product.owner}: {name}")
            sql = product.sql.format_map(inputs)
            connection.execute(f"CREATE TABLE {artifact} AS {sql}")
            if corrupt:
                connection.execute(f"UPDATE {artifact} SET net = net + 1")
            checks = self._verify(connection, name, artifact)
            connection.execute(
                "INSERT INTO verified_artifact VALUES (?, ?, ?, ?, ?, ?)",
                [artifact, name, self.source, product.contract, json.dumps(inputs), json.dumps(checks)],
            )
        log(f"VERIFIED {monotonic():.3f} {name} {artifact} ({checks['rows']:,} rows)")
        return artifact

    def _verify(self, connection, name, artifact):
        product = PRODUCTS[name]
        reference = "reference_" + uuid4().hex
        connection.execute(f"CREATE TEMP TABLE {reference} AS {product.reference}")
        def schema(table):
            return [row[:2] for row in connection.execute(f"DESCRIBE {table}").fetchall()]

        if schema(artifact) != schema(reference):
            raise ContractError(f"{name}: schema mismatch")
        grain = ", ".join(product.grain)
        has_null = " OR ".join(f"{column} IS NULL" for column in product.grain)
        if connection.execute(f"""
            SELECT 1 FROM {artifact} GROUP BY {grain}
            HAVING count(*) > 1 OR {has_null} LIMIT 1
        """).fetchone():
            raise ContractError(f"{name}: duplicate or null grain")
        if connection.execute(f"""
            (SELECT * FROM {artifact} EXCEPT ALL SELECT * FROM {reference})
            UNION ALL
            (SELECT * FROM {reference} EXCEPT ALL SELECT * FROM {artifact})
            LIMIT 1
        """).fetchone():
            raise ContractError(f"{name}: raw-source reconciliation failed")
        rows = connection.execute(f"SELECT count(*) FROM {artifact}").fetchone()[0]
        return {"rows": rows, "schema": True, "grain": True, "reconciled": True}

    def publish(self, base, manifest):
        manifest = dict(manifest)
        release_id = uuid4().hex
        with self.publish_lock, self.connection() as connection, transaction(connection):
            current = connection.execute("SELECT id FROM active_release WHERE slot = 1").fetchone()[0]
            if current != base.id:
                raise StaleRelease(f"base {base.id} was superseded by {current}")
            if manifest.keys() != PRODUCTS.keys():
                raise PublicationError("Release must contain exactly the declared products")
            for name, product in PRODUCTS.items():
                inputs = {dep: manifest[dep] for dep in product.dependencies}
                row = connection.execute("""
                    SELECT product, source, contract, inputs, checks
                    FROM verified_artifact WHERE id = ?
                """, [manifest[name]]).fetchone()
                if row is None or row[:3] != (name, self.source, product.contract):
                    raise PublicationError(f"{name}: matching verification evidence is missing")
                checks = json.loads(row[4])
                if any(checks.get(check) is not True for check in ("schema", "grain", "reconciled")):
                    raise PublicationError(f"{name}: contract checks did not pass")
                if json.loads(row[3]) != inputs:
                    raise PublicationError(f"{name}: artifact inputs differ from release manifest")
            connection.execute("INSERT INTO release VALUES (?, ?)", [release_id, json.dumps(manifest)])
            connection.execute("UPDATE active_release SET id = ? WHERE slot = 1", [release_id])
        return Release(release_id, MappingProxyType(manifest))
