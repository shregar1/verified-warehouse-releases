import duckdb
from contextlib import closing
from types import MappingProxyType
from unittest import TestCase

from dtos.repository.releases import ReplayKey, StoredReplay
from migrations.records import initialize_catalog
from models.release import Release
from repositories.warehouse.catalog import ReleaseRepository
from tests.repositories.warehouse.abstraction import IWarehouseRepositoryTest


class ReleaseRepositoryTests(IWarehouseRepositoryTest, TestCase):
    def test_replay_is_scoped_and_expires(self):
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
