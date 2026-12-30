"""DuckDB statements. The warehouse service holds the publication lock across repository transactions."""

import json
from types import MappingProxyType

from fastapi import Depends

from constants.model import Model
from dependencies.dto import DTODependency
from dependencies.model import ModelDependency
from dtos.repository.releases import ReplayKey, StoredReplay
from models.release import Candidate, Release
from repositories.warehouse.abstraction import IWarehouseRepository


class CandidateRepository(IWarehouseRepository):
    def simulate_legacy_contracts(self, connection):
        """Downgrade evidence in a disposable simulation catalog."""
        connection.execute("UPDATE verified_artifact SET contract = 1")

    def __init__(self, *, model: type[Candidate] = Depends(ModelDependency(Model.CANDIDATE))):
        self.model = model

    @IWarehouseRepository.step(__name__, "warehouse.candidate")
    def stage(self, base_id, manifest):
        return self.model(base_id, MappingProxyType(dict(manifest)))

    @IWarehouseRepository.step(__name__, "warehouse.record")
    def record(self, connection, artifact, name, source, contract, inputs, checks):
        connection.execute(
            "INSERT INTO verified_artifact (id,product,source,contract,inputs,checks) VALUES (?, ?, ?, ?, ?, ?)",
            [artifact, name, source, contract, json.dumps(inputs), json.dumps(checks)],
        )

    @IWarehouseRepository.step(__name__, "warehouse.artifact_catalog")
    def artifact_catalog(self, connection, manifest):
        rows = connection.execute(
            """
            SELECT a.id, a.product, a.source, a.contract, a.inputs, a.checks
            FROM verified_artifact a
            JOIN duckdb_tables() t ON a.id = t.table_name
            WHERE t.database_name = current_database() AND t.schema_name = 'main'
              AND a.id IN (SELECT unnest(?::VARCHAR[]))
        """,
            [list(manifest.values())],
        ).fetchall()
        return {row[0]: row[1:] for row in rows}


class ReleaseRepository(IWarehouseRepository):
    stored_replay_dto = DTODependency(StoredReplay)

    def __init__(self, *, model: type[Release] = Depends(ModelDependency(Model.RELEASE))):
        self.model = model

    @IWarehouseRepository.step(__name__, "warehouse.refresh_replay")
    def replay(self, connection, scope_hash):
        row = connection.execute(
            """
            SELECT request_hash, release_id, artifacts FROM refresh_replay
            WHERE scope_hash = ? AND NOT is_deleted
            AND created_at > timezone('UTC', now()) - INTERVAL '24 hours'
        """,
            [scope_hash],
        ).fetchone()
        if row:
            return self.stored_replay_dto(
                row[0], self.model(row[1], MappingProxyType(json.loads(row[2])))
            )

    @IWarehouseRepository.step(__name__, "warehouse.save_refresh")
    def save_refresh(self, connection, replay: ReplayKey, release):
        connection.execute("""
            DELETE FROM refresh_replay
            WHERE created_at <= timezone('UTC', now()) - INTERVAL '24 hours' OR is_deleted
        """)
        connection.execute(
            """
            INSERT INTO refresh_replay (scope_hash, request_hash, release_id, artifacts)
            VALUES (?, ?, ?, ?)
        """,
            [replay.scope_hash, replay.request_hash, release.id, json.dumps(dict(release.artifacts))],
        )

    @IWarehouseRepository.step(__name__, "warehouse.active")
    def active(self, connection):
        release_id, manifest = connection.execute("""
            SELECT a.id, r.artifacts FROM active_release a
            LEFT JOIN release r ON a.id = r.id WHERE a.slot = 1
        """).fetchone()
        return self.model(release_id, MappingProxyType(json.loads(manifest) if manifest else {}))

    @IWarehouseRepository.step(__name__, "warehouse.current_id")
    def current_id(self, connection):
        return connection.execute("SELECT id FROM active_release WHERE slot = 1").fetchone()[0]

    @IWarehouseRepository.step(__name__, "warehouse.publish")
    def publish(self, connection, release_id, manifest):
        connection.execute(
            "INSERT INTO release (id,artifacts) VALUES (?, ?)", [release_id, json.dumps(manifest)]
        )
        connection.execute(
            "UPDATE active_release SET id = ?, updated_at = timezone('UTC',now()) WHERE slot = 1",
            [release_id],
        )
        return self.model(release_id, MappingProxyType(dict(manifest)))

    @IWarehouseRepository.step(__name__, "warehouse.artifact_tables")
    def artifact_tables(self, connection):
        return [
            table
            for (table,) in connection.execute("""
            SELECT table_name FROM duckdb_tables()
            WHERE database_name = current_database() AND schema_name = 'main'
              AND regexp_full_match(table_name, 'artifact_[0-9a-f]{32}')
        """).fetchall()
        ]

    @IWarehouseRepository.step(__name__, "warehouse.retire")
    def retire(self, connection, unreachable, active):
        for table in unreachable:
            connection.execute(f"DROP TABLE {table}")
        connection.execute(
            "DELETE FROM verified_artifact WHERE id IN (SELECT unnest(?::VARCHAR[]))", [unreachable]
        )
        connection.execute("DELETE FROM release WHERE id IS DISTINCT FROM ?", [active.id])
