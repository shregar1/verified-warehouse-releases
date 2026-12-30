import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch

from app import Application
from exceptions.warehouse import PublicationError
from repositories.warehouse.catalog import ReleaseRepository
from scripts.client import ReferenceClient
from scripts.demo import REPORT
from services.warehouse import Warehouse
from tests.services.abstraction import IServiceTest


class ReplayTests(IServiceTest, unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.path = Path(scratch.name) / "test.duckdb"
        self.open_app()
        self.addCleanup(lambda: self.warehouse.close())

    def open_app(self):
        self.warehouse = Warehouse(self.path, 0.01)
        self.client = ReferenceClient(
            Application(self.warehouse, "reader", "operator"),
            headers={"Authorization": "Bearer operator"},
        )

    def refresh(self, products=None, key="one"):
        return self.client.post(
            "/refresh",
            json={"products": products or []},
            headers={"Idempotency-Key": key},
        )

    def test_operator_isolation(self):
        ids = []
        for name in ("operator.one", "operator.two"):
            user = {"username": name, "password": "local test only!"}
            created = self.client.post("/auth/users", json={**user, "role": "operator"})
            self.assertEqual(created.status_code, 201, created.text)
            login = self.client.post("/auth/login", json=user)
            token = login.json()["data"]["access_token"]
            headers = {"Authorization": "Bearer " + token, "Idempotency-Key": "shared"}
            first = self.client.post("/refresh", json={}, headers=headers)
            self.assertEqual(first.headers["Idempotency-Replayed"], "false")
            ids.append(first.json()["data"]["id"])
            retry = self.client.post("/refresh", json={}, headers=headers)
            self.assertEqual(retry.json()["data"]["id"], ids[-1])
            self.assertEqual(retry.headers["Idempotency-Replayed"], "true")
        self.assertNotEqual(*ids)

    def test_durable_refresh(self):
        self.assertEqual(self.client.post("/refresh", json={}).status_code, 200)
        first = self.refresh([REPORT])
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(first.headers["Idempotency-Replayed"], "false")
        latest = self.refresh([REPORT], "two").json()["data"]
        self.warehouse.close()
        self.open_app()
        with (
            patch.object(self.warehouse, "build") as build,
            patch.object(self.warehouse, "prune") as prune,
        ):
            retry = self.refresh([REPORT])
            self.assertEqual(retry.headers["Idempotency-Replayed"], "true")
            self.assertEqual(first.json()["data"], retry.json()["data"])
            self.assertNotEqual(
                first.json()["transactionUrn"], retry.json()["transactionUrn"]
            )
            self.assertEqual(self.refresh().status_code, 409)
            self.assertEqual(self.client.get("/release").json()["data"], latest)
            build.assert_not_called()
            prune.assert_not_called()
        with self.warehouse.connection() as db:
            db.execute(
                "UPDATE refresh_replay SET created_at = created_at - INTERVAL '25 hours'"
            )
        self.assertEqual(self.refresh().headers["Idempotency-Replayed"], "false")

    def test_concurrent_and_retry_after_rollback(self):
        started, resume = Event(), Event()
        build = self.warehouse.build

        def pause(*args):
            started.set()
            resume.wait(10)
            return build(*args)

        with (
            ThreadPoolExecutor(1) as pool,
            patch.object(self.warehouse, "build", side_effect=pause),
        ):
            future = pool.submit(self.refresh)
            try:
                self.assertTrue(started.wait(5))
                conflict = self.refresh()
                self.assertEqual(conflict.status_code, 409)
                self.assertEqual(
                    conflict.json()["responseKey"], "IDEMPOTENCY_IN_PROGRESS"
                )
            finally:
                resume.set()
            self.assertEqual(future.result().status_code, 200)
        before = self.warehouse.active()
        with patch.object(
            ReleaseRepository, "save_refresh", side_effect=PublicationError()
        ):
            self.assertEqual(self.refresh(key="retry").status_code, 500)
        self.assertEqual(self.warehouse.active(), before)
        self.assertEqual(
            self.refresh(key="retry").headers["Idempotency-Replayed"], "false"
        )
