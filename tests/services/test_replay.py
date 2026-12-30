"""Test replay behavior.

Run these cases with python -m unittest tests.services.test_replay.

Class:
    ReplayTests: Exercise replay behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, Event
from unittest.mock import patch

from app import Application
from exceptions.warehouse import PublicationError
from repositories.warehouse.catalog import ReleaseRepository
from scripts.client import ReferenceClient
from scripts.demo import REPORT, SALES
from services.warehouse import Warehouse
from tests.services.abstraction import IServiceTest


class ReplayTests(IServiceTest, unittest.TestCase):
    """Exercise replay behavior.

    Attributes:
        None.

    Methods:
        setUp() (None): Prepare isolated fixtures for each test.
        open_app() (None): Open app.
        refresh(products=None, key='one') (Any): Return refresh for ReplayTests.
        test_parallel_squads_retry_from_the_winning_manifest() (None): Verify that parallel squads retry from the winning manifest.
        test_operator_isolation() (None): Verify that operator isolation.
        test_durable_refresh() (None): Verify that durable refresh.
        test_concurrent_and_retry_after_rollback() (None): Verify that concurrent and retry after rollback.

    Example:
        None.
    """

    def setUp(self):
        """Prepare isolated fixtures for each test.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.path = Path(scratch.name) / "test.duckdb"
        self.open_app()
        self.addCleanup(lambda: self.warehouse.close())

    def open_app(self):
        """Open app.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        self.warehouse = Warehouse(self.path, 0.01)
        self.client = ReferenceClient(
            Application(self.warehouse, "reader", "operator"),
            headers={"Authorization": "Bearer operator"},
        )

    def refresh(self, products=None, key="one"):
        """Return refresh for ReplayTests.

        Args:
            products (Iterable[str] | None): Product names or definitions involved in the operation.
            key (str): Lookup key for the requested entry.

        Returns:
            Any: Refresh result for ReplayTests.

        Raises:
            None.
        """
        return self.client.post(
            "/refresh",
            json={"products": products or []},
            headers={"Idempotency-Key": key},
        )

    def test_parallel_squads_retry_from_the_winning_manifest(self):
        """Verify that parallel squads retry from the winning manifest.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        shipping = "daily_shipmode_performance"
        self.assertEqual(self.refresh(key="init").status_code, 200)
        pinned = self.warehouse.reader()
        before = pinned.sample(REPORT)
        build = self.warehouse.build
        ready = Barrier(2, timeout=30)

        def stage(*args, **kwargs):
            """Stage test replay.

            Args:
                args (tuple): Additional positional arguments.
                kwargs (dict): Additional keyword arguments.

            Returns:
                Any: Candidate returned to the caller.

            Raises:
                None.
            """
            candidate = build(*args, **kwargs)
            ready.wait()
            return candidate

        with (
            self.client,
            patch.object(self.warehouse, "build", side_effect=stage),
            patch.object(self.warehouse, "prune", wraps=self.warehouse.prune) as prune,
            ThreadPoolExecutor(max_workers=2) as workers,
        ):
            requests = {name: workers.submit(self.refresh, [name], name) for name in (SALES, shipping)}
            statuses = {future.result().status_code: name for name, future in requests.items()}
            self.assertEqual(set(statuses), {200, 409})
            prune.assert_called_once()
        winner = self.warehouse.active()
        loser = statuses[409]
        self.assertEqual(self.refresh([loser], loser).status_code, 200)
        latest = self.warehouse.active()
        self.assertEqual(latest.artifacts[statuses[200]], winner.artifacts[statuses[200]])
        for name in (loser, REPORT):
            self.assertNotEqual(latest.artifacts[name], winner.artifacts[name])
        self.assertEqual(pinned.sample(REPORT), before)
        self.assertEqual(self.refresh([loser], loser).headers["Idempotency-Replayed"], "true")
        self.assertEqual(self.warehouse.active(), latest)

    def test_operator_isolation(self):
        """Verify that operator isolation.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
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
        """Verify that durable refresh.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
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
        """Verify that concurrent and retry after rollback.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        started, resume = Event(), Event()
        build = self.warehouse.build

        def pause(*args):
            """Return pause.

            Args:
                args (tuple): Additional positional arguments.

            Returns:
                Any: Pause result.

            Raises:
                None.
            """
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
