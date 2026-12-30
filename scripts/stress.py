"""Concurrent warehouse requests with a deterministic failure before publication."""

import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch

from app import Application
from dependencies.exception import ExceptionDependency
from exceptions.warehouse import ContractError
from scripts.abstraction import IScript
from scripts.client import ReferenceClient as TestClient
from scripts.demo import REPORT, SHARED
from services.warehouse import Warehouse


def operator_client(warehouse):
    return TestClient(
        Application(warehouse, "reader", "operator"), headers={"Authorization": "Bearer operator"}
    )


class RecoveryStress(unittest.TestCase, IScript):
    def read(self):
        response = self.client.get(f"/products/{REPORT}")
        self.assertEqual(response.status_code, 200)
        return response.json()["data"]

    def refresh(self):
        return self.client.post("/refresh", json={"products": [SHARED]})

    def publish(self, previous=None):
        response = self.refresh()
        self.assertEqual(response.status_code, 200)
        release = response.json()["data"]
        report = self.read()
        self.assertEqual(report["release"], release["id"])
        self.assertEqual(report["artifact"], release["artifacts"][REPORT])
        if previous:
            self.assertNotEqual(previous["release"], report["release"])
            self.assertNotEqual(previous["artifact"], report["artifact"])
            self.assertEqual(previous["rows"], report["rows"])
            self.assertEqual(previous["sample"], report["sample"])
        return report

    def fail_under_load(self, warehouse, pool, before):
        ready, finish = Event(), Event()
        build = warehouse.build

        def interrupted(*args, **kwargs):
            build(*args, **kwargs)
            ready.set()
            self.assertTrue(finish.wait(60), "competing requests stalled")
            raise ExceptionDependency.create(ContractError, "injected after build")

        def challenge(index):
            if index % 3 == 0:
                self.assertEqual(self.read(), before)
            elif index % 3 == 1:
                self.assertEqual(self.refresh().status_code, 409)
            else:
                invalid = self.client.post("/refresh", json={"products": [REPORT, "unknown"]})
                self.assertEqual(invalid.status_code, 422)

        with patch.object(warehouse, "build", side_effect=interrupted):
            pending = pool.submit(self.refresh)
            try:
                self.assertTrue(ready.wait(60), "build did not reach publication")
                list(pool.map(challenge, range(120)))
            finally:
                finish.set()
            response = pending.result(timeout=60)
            self.assertEqual(response.status_code, 500)
            self.assertEqual(response.json()["responseMessage"], "Refresh failed")
        self.assertEqual(self.read(), before)
        print("PASS 40 consistent reads, 40 conflicts, 40 invalid requests and failed publication")

    def test_recovery(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "stress.duckdb"
            with (
                closing(Warehouse(path, 0.01)) as warehouse,
                operator_client(warehouse) as self.client,
                ThreadPoolExecutor(max_workers=12) as pool,
            ):
                before = self.publish()
                self.fail_under_load(warehouse, pool, before)
                previous = self.publish(before)
                for _ in range(5):
                    readers = [pool.submit(self.read) for _ in range(8)]
                    writer = pool.submit(self.publish, previous)
                    readers.extend(pool.submit(self.read) for _ in range(24))
                    current = writer.result(timeout=60)
                    for reader in readers:
                        self.assertIn(reader.result(timeout=60), (previous, current))
                    previous = current
                print("PASS retry and 160 reads across five full refreshes")
            with closing(Warehouse(path, 0.01)) as reopened, operator_client(reopened) as self.client:
                self.assertEqual(self.read(), previous)
                print("PASS release survived reopen")
