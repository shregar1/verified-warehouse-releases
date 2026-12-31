"""DuckDB statements. The warehouse service holds the publication lock across repository transactions.

Import CandidateRepository, ReleaseRepository from repositories.warehouse.catalog. Obtain the repository through its dependency provider.

Class:
    CandidateRepository: Record verification evidence and assemble unpublished product manifests.
    ReleaseRepository: Store the active release, publication history and committed refresh results.

Method:
    None.

Var:
    measure (Callable): Time active release reads.

Example:
    >>> from repositories.warehouse.catalog import CandidateRepository
    >>> from inspect import signature
    >>> 'connection' in signature(CandidateRepository.simulate_legacy_contracts).parameters
    True
"""

import json
import re
from types import MappingProxyType

from fastapi import Depends

from constants.model import Model
from dependencies.dto import DTODependency
from dependencies.exception import ExceptionDependency
from dependencies.model import ModelDependency
from dependencies.utility import UtilityDependency
from dtos.repository.releases import ReplayKey, StoredReplay
from exceptions.app.warehouse import PublicationError
from models.release import Candidate, Release
from repositories.warehouse.abstraction import IWarehouseRepository


measure = UtilityDependency("measure").get()


class CandidateRepository(IWarehouseRepository):
    """Record verification evidence and assemble unpublished product manifests.

    Attributes:
        model (type[Candidate]): Model type used to represent stored records.

    Methods:
        simulate_legacy_contracts(connection) (None): Downgrade evidence in a disposable simulation catalog.
        stage(base_id, manifest) (Candidate): Freeze the proposed manifest together with its base release identifier.
        record(connection, artifact, name, source, contract, inputs, checks) (None): Persist the product version and the checks completed in this transaction.
        artifact_catalog(connection, manifest) (dict): Fetch verification records backed by physical artifact tables.

    Example:
        >>> from repositories.warehouse.catalog import CandidateRepository
        >>> from inspect import signature
        >>> 'connection' in signature(CandidateRepository.simulate_legacy_contracts).parameters
        True
    """

    def simulate_legacy_contracts(self, connection):
        """Downgrade evidence in a disposable simulation catalog.

        Args:
            connection (Connection): Open database connection for this unit of work.

        Returns:
            None.

        Raises:
            None.
        """
        connection.execute("UPDATE verified_artifact SET contract = 1")

    def __init__(self, *, model: type[Candidate] = Depends(ModelDependency(Model.CANDIDATE))):
        """Initialize CandidateRepository with model.

        Args:
            model (type[Candidate]): Model type used to represent stored records.

        Returns:
            None.

        Raises:
            None.
        """
        self.model = model

    @IWarehouseRepository.step(__name__, "warehouse.candidate")
    def stage(self, base_id, manifest):
        """Freeze the proposed manifest together with its base release identifier.

        Args:
            base_id (Any): Release from which the candidate was built.
            manifest (Mapping): Mapping from product names to artifact tables.

        Returns:
            Candidate: Stage result for CandidateRepository.

        Raises:
            None.
        """
        return self.model(base_id, MappingProxyType(dict(manifest)))

    @IWarehouseRepository.step(__name__, "warehouse.record")
    def record(self, connection, artifact, name, source, contract, inputs, checks):
        """Persist the product version and the checks completed in this transaction.

        Args:
            connection (Connection): Open database connection for this unit of work.
            artifact (str): Physical table holding a product version.
            name (Any): Name that identifies the requested item.
            source (str): Source snapshot or input from which records are derived.
            contract (Any): Contract.
            inputs (Mapping): Inputs required by the operation.
            checks (Mapping): Recorded verification results.

        Returns:
            None.

        Raises:
            None.
        """
        connection.execute(
            "INSERT INTO verified_artifact (id,product,source,contract,inputs,checks) VALUES (?, ?, ?, ?, ?, ?)",
            [artifact, name, source, contract, json.dumps(inputs), json.dumps(checks)],
        )

    @IWarehouseRepository.step(__name__, "warehouse.artifact_catalog")
    def artifact_catalog(self, connection, manifest):
        """Fetch verification records backed by physical artifact tables.

        Args:
            connection (Connection): Open database connection for this unit of work.
            manifest (Mapping): Mapping from product names to artifact tables.

        Returns:
            dict: Artifact catalog result for CandidateRepository.

        Raises:
            None.
        """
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
    """Store the active release, publication history and committed refresh results.

    Attributes:
        stored_replay_dto (DTODependency): Injected DTO dependency.
        model (type[Release]): Model type used to represent stored records.

    Methods:
        replay(connection, scope_hash) (StoredReplay | None): Find a matching committed refresh inside the replay window.
        save_refresh(connection, replay, release) (None): Remove expired entries and store the result with the publication transaction.
        active(connection) (Release): Resolve the active pointer and reject missing or malformed published manifests.
        current_id(connection) (str | None): Read the release identifier selected by the active slot.
        publish(connection, release_id, manifest) (Release): Store the new manifest and update the active slot in the caller’s transaction.
        artifact_tables(connection) (list[str]): Enumerate physical artifact tables eligible for retention checks.
        retire(connection, unreachable, active) (None): Drop unreachable artifacts and retire superseded release records.

    Example:
        >>> from repositories.warehouse.catalog import ReleaseRepository
        >>> from inspect import signature
        >>> 'connection' in signature(ReleaseRepository.replay).parameters
        True
    """
    stored_replay_dto = DTODependency(StoredReplay)

    def __init__(self, *, model: type[Release] = Depends(ModelDependency(Model.RELEASE))):
        """Initialize ReleaseRepository with model.

        Args:
            model (type[Release]): Model type used to represent stored records.

        Returns:
            None.

        Raises:
            None.
        """
        self.model = model

    @IWarehouseRepository.step(__name__, "warehouse.refresh_replay")
    def replay(self, connection, scope_hash):
        """Find a matching committed refresh inside the replay window.

        Args:
            connection (Connection): Open database connection for this unit of work.
            scope_hash (str): Scope hash.

        Returns:
            StoredReplay | None: Replay result for ReleaseRepository.

        Raises:
            None.
        """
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
        """Remove expired entries and store the result with the publication transaction.

        Args:
            connection (Connection): Open database connection for this unit of work.
            replay (ReplayKey): Replay information to commit with the release.
            release (Release): Published snapshot used for this operation.

        Returns:
            None.

        Raises:
            None.
        """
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
        """Resolve the active pointer and reject missing or malformed published manifests.

        Args:
            connection (Connection): Open database connection for this unit of work.

        Returns:
            Release: Active result for ReleaseRepository.

        Raises:
            PublicationError: Active release manifest is unavailable.
        """
        with measure("db_query"):
            row = connection.execute("""
                SELECT a.id, r.artifacts, EXISTS (SELECT 1 FROM release)
                FROM active_release a
                LEFT JOIN release r ON a.id = r.id AND NOT r.is_deleted
                WHERE a.slot = 1 AND NOT a.is_deleted
            """).fetchone()
        # Only a fresh warehouse has no active release. Prune relies on this distinction.
        if row == (None, None, False):
            return self.model(None, MappingProxyType({}))
        manifest = json.loads(row[1]) if row and row[1] else None
        if not isinstance(manifest, dict) or not manifest or any(
            not name or not isinstance(table, str) or not re.fullmatch(r"artifact_[0-9a-f]{32}", table)
            for name, table in manifest.items()
        ):
            raise ExceptionDependency.create(PublicationError, "Active release manifest is unavailable")
        return self.model(row[0], MappingProxyType(manifest))

    @IWarehouseRepository.step(__name__, "warehouse.current_id")
    def current_id(self, connection):
        """Read the release identifier selected by the active slot.

        Args:
            connection (Connection): Open database connection for this unit of work.

        Returns:
            str | None: Current id result for ReleaseRepository.

        Raises:
            None.
        """
        return connection.execute("SELECT id FROM active_release WHERE slot = 1").fetchone()[0]

    @IWarehouseRepository.step(__name__, "warehouse.publish")
    def publish(self, connection, release_id, manifest):
        """Store the new manifest and update the active slot in the caller’s transaction.

        Args:
            connection (Connection): Open database connection for this unit of work.
            release_id (str): Identifier of the selected release.
            manifest (Mapping): Mapping from product names to artifact tables.

        Returns:
            Release: Publish result for ReleaseRepository.

        Raises:
            None.
        """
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
        """Enumerate physical artifact tables eligible for retention checks.

        Args:
            connection (Connection): Open database connection for this unit of work.

        Returns:
            list[str]: Artifact tables result for ReleaseRepository.

        Raises:
            None.
        """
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
        """Drop unreachable artifacts and retire superseded release records.

        Args:
            connection (Connection): Open database connection for this unit of work.
            unreachable (Any): Unreachable.
            active (Any): Active.

        Returns:
            None.

        Raises:
            None.
        """
        for table in unreachable:
            connection.execute(f"DROP TABLE {table}")
        connection.execute(
            "DELETE FROM verified_artifact WHERE id IN (SELECT unnest(?::VARCHAR[]))", [unreachable]
        )
        connection.execute("DELETE FROM release WHERE id IS DISTINCT FROM ?", [active.id])
