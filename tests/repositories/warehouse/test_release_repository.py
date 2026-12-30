"""Test release repository behavior.

Run these cases with python -m unittest tests.repositories.warehouse.test_release_repository.

Class:
    ReleaseRepositoryTests: Exercise release repository behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

import duckdb
from contextlib import closing
from types import MappingProxyType
from unittest import TestCase

from dtos.repository.releases import ReplayKey, StoredReplay
from exceptions.app.warehouse import PublicationError
from migrations.records import initialize_catalog
from models.release import Release
from repositories.warehouse.catalog import ReleaseRepository
from tests.repositories.warehouse.abstraction import IWarehouseRepositoryTest


class ReleaseRepositoryTests(IWarehouseRepositoryTest, TestCase):
    """Exercise release repository behavior.

    Attributes:
        None.

    Methods:
        test_replay_is_scoped_and_expires() (None): Verify that replay is scoped and expires.
        test_active_fails_closed_if_catalog_loses_the_published_manifest() (None): Verify that active fails closed if catalog loses the published manifest.

    Example:
        None.
    """

    def test_replay_is_scoped_and_expires(self):
        """Verify that replay is scoped and expires.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        db = self.enterContext(closing(duckdb.connect()))
        initialize_catalog(db)
        repo = ReleaseRepository(model=Release)
        key = ReplayKey(scope_hash="scope", request_hash="payload")
        release = Release("r1", MappingProxyType({"monthly": "artifact"}))
        repo.save_refresh(db, key, release)
        self.assertEqual(repo.replay(db, "scope"), StoredReplay("payload", release))
        self.assertIsNone(repo.replay(db, "other"))
        db.execute(
            "UPDATE refresh_replay SET created_at = created_at - INTERVAL '25 hours'"
        )
        self.assertIsNone(repo.replay(db, "scope"))

    def test_active_fails_closed_if_catalog_loses_the_published_manifest(self):
        """Verify that active fails closed if catalog loses the published manifest.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        db = self.enterContext(closing(duckdb.connect()))
        initialize_catalog(db)
        repo = ReleaseRepository(model=Release)
        self.assertIsNone(repo.active(db).id)
        repo.publish(db, "r1", {"monthly": "artifact_" + "a" * 32})
        self.assertEqual(repo.active(db).id, "r1")
        for statement in (
            "DELETE FROM release",
            "UPDATE release SET is_deleted=true",
            "UPDATE release SET artifacts=NULL",
            "UPDATE release SET artifacts='[]'",
            "UPDATE release SET artifacts='{}'",
            """UPDATE release SET artifacts='{"monthly":"missing"}'""",
            "UPDATE active_release SET id=NULL",
            "DELETE FROM active_release",
        ):
            with self.subTest(statement=statement):
                db.execute("BEGIN")
                try:
                    db.execute(statement)
                    with self.assertRaises(PublicationError):
                        repo.active(db)
                finally:
                    db.execute("ROLLBACK")
