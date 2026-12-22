from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import subprocess
import sys
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from types import MappingProxyType
from unittest.mock import patch

from demo import REPORT, SALES, SHARED
from products import PRODUCTS
from warehouse import ContractError, PublicationError, StaleRelease, Warehouse, transaction


def quiet(_message):
    pass


class WarehouseTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.path = Path(scratch.name) / "test.duckdb"
        self.warehouse = Warehouse(self.path, 0.01)
        empty = self.warehouse.active()
        self.base = self.warehouse.publish(self.warehouse.build(empty, (), log=quiet))

    def test_stale_dependency_race_recovers_and_reader_stays_pinned(self):
        warehouse = self.warehouse
        pinned = warehouse.reader()
        previous_sales = pinned.sample(SALES)
        stale = warehouse.build(self.base, (SALES,), log=quiet)
        winner = warehouse.publish(warehouse.build(self.base, (SHARED,), log=quiet))
        self.assertNotEqual(stale.artifacts[SHARED], winner.artifacts[SHARED])
        with self.assertRaises(StaleRelease):
            warehouse.publish(stale)
        self.assertEqual(warehouse.active(), winner)

        mixed = dict(winner.artifacts)
        mixed[SALES] = stale.artifacts[SALES]
        with self.assertRaisesRegex(PublicationError, "inputs differ"):
            warehouse.publish(replace(stale, base_id=winner.id, artifacts=MappingProxyType(mixed)))
        self.assertEqual(warehouse.active(), winner)

        recovered = warehouse.publish(warehouse.build(winner, (SALES,), log=quiet))
        self.assertEqual(recovered.artifacts[SHARED], winner.artifacts[SHARED])
        self.assertNotEqual(recovered.artifacts[SALES], stale.artifacts[SALES])
        self.assertNotEqual(recovered.artifacts[REPORT], winner.artifacts[REPORT])
        self.assertEqual(warehouse.reader().release, recovered)
        self.assertEqual(pinned.release, self.base)
        self.assertEqual(pinned.sample(SALES), previous_sales)
        self.assertGreater(pinned.count(REPORT), 0)

    def test_independent_squads_have_concurrent_transactions(self):
        gate = Barrier(2)

        def synchronize(message):
            if message.startswith("START") and message.endswith((SALES, "daily_shipmode_performance")):
                gate.wait(timeout=10)

        candidate = self.warehouse.build(self.base, (SHARED,), log=synchronize)
        self.assertEqual(candidate.artifacts.keys(), self.base.artifacts.keys())

    def test_failed_contract_keeps_previous_release(self):
        sales = PRODUCTS[SALES]
        incorrect = replace(sales, sql=sales.sql.replace("sum(net) AS net", "sum(net) + 1 AS net"))
        with patch.dict(PRODUCTS, {SALES: incorrect}):
            with self.assertRaisesRegex(ContractError, "raw-source reconciliation"):
                self.warehouse.build(self.base, (SHARED,), log=quiet)
        self.assertEqual(self.warehouse.reader().release, self.base)

    def test_interrupted_build_recovers_after_reopen(self):
        def interrupt(message):
            event, _, product, _ = message.split(maxsplit=3)
            if event == "VERIFIED" and product == SHARED:
                raise InterruptedError("Stopped after verifying the shared model")

        with self.assertRaises(InterruptedError):
            self.warehouse.build(self.base, (SHARED,), log=interrupt)
        reopened = Warehouse(self.path, 0.01)
        self.assertEqual(reopened.reader().release, self.base)
        recovered = reopened.publish(reopened.build(self.base, (SHARED,), log=quiet))
        self.assertEqual(reopened.reader().release, recovered)
        self.assertNotEqual(self.base.artifacts[SHARED], recovered.artifacts[SHARED])

    def test_process_exit_before_publish_keeps_previous_release(self):
        child = """
import os
import sys
from demo import SALES
from warehouse import Warehouse

warehouse = Warehouse(sys.argv[1], 0.01)
warehouse.build(warehouse.active(), (SALES,), log=lambda _: None)
os._exit(42)
"""
        process = subprocess.run([sys.executable, "-c", child, str(self.path)], timeout=30)
        self.assertEqual(process.returncode, 42)
        reopened = Warehouse(self.path, 0.01)
        self.assertEqual(reopened.reader().release, self.base)
        recovered = reopened.publish(reopened.build(self.base, (SALES,), log=quiet))
        self.assertEqual(reopened.reader().release, recovered)

    def test_unverified_artifact_cannot_publish(self):
        candidate = self.warehouse.build(self.base, (), log=quiet)
        invalid = dict(candidate.artifacts, **{SALES: "missing_artifact"})
        with self.assertRaisesRegex(PublicationError, "verification evidence"):
            self.warehouse.publish(replace(candidate, artifacts=MappingProxyType(invalid)))
        self.assertEqual(self.warehouse.active(), self.base)

    def test_invalid_scale_never_opens_database(self):
        path = self.path.with_name("invalid.duckdb")
        for scale in (0, -1, float("nan"), float("inf")):
            with self.subTest(scale=scale):
                with self.assertRaisesRegex(ValueError, "finite and positive"):
                    Warehouse(path, scale)
                self.assertFalse(path.exists())

    def test_competing_publishers_have_one_winner(self):
        warehouse = self.warehouse
        candidates = [warehouse.build(self.base, (SALES,), log=quiet) for _ in range(2)]
        gate = Barrier(2)

        def publish(candidate):
            gate.wait(timeout=10)
            try:
                return warehouse.publish(candidate)
            except StaleRelease:
                return None

        with ThreadPoolExecutor(max_workers=2) as pool:
            winners = [release for release in pool.map(publish, candidates) if release]
        self.assertEqual(winners, [warehouse.active()])
        self.assertNotEqual(winners[0].id, self.base.id)

    def test_failure_after_pointer_update_rolls_back_release(self):
        warehouse = self.warehouse
        candidate = warehouse.build(self.base, (SALES,), log=quiet)

        @contextmanager
        def fail_before_commit(connection):
            with transaction(connection):
                yield
                raise InterruptedError("Stopped after updating the pointer")

        with patch("warehouse.transaction", fail_before_commit):
            with self.assertRaises(InterruptedError):
                warehouse.publish(candidate)

        self.assertEqual(warehouse.reader().release, self.base)
        with warehouse.connection() as connection:
            self.assertEqual(connection.execute("SELECT count(*) FROM release").fetchone(), (1,))
        recovered = warehouse.publish(candidate)
        self.assertEqual(warehouse.reader().release, recovered)


if __name__ == "__main__":
    unittest.main()
