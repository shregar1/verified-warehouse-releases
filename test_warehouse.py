import subprocess
import sys
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch

from demo import REPORT, SALES, SHARED
from products import PRODUCTS
from warehouse import ContractError, PublicationError, StaleRelease, Warehouse


def quiet(_message):
    pass


class WarehouseTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.path = Path(scratch.name) / "test.duckdb"
        self.warehouse = Warehouse(self.path, 0.01)
        empty = self.warehouse.active()
        self.base = self.warehouse.publish(empty, self.warehouse.build(empty, (), log=quiet))

    def test_stale_dependency_race_recovers_and_reader_stays_pinned(self):
        warehouse = self.warehouse
        pinned = warehouse.reader()
        previous_sales = pinned.sample(SALES)
        stale = warehouse.build(self.base, (SALES,), log=quiet)
        winner = warehouse.publish(self.base, warehouse.build(self.base, (SHARED,), log=quiet))
        self.assertNotEqual(stale[SHARED], winner.artifacts[SHARED])
        with self.assertRaises(StaleRelease):
            warehouse.publish(self.base, stale)
        self.assertEqual(warehouse.active(), winner)

        mixed = dict(winner.artifacts)
        mixed[SALES] = stale[SALES]
        with self.assertRaisesRegex(PublicationError, "inputs differ"):
            warehouse.publish(winner, mixed)
        self.assertEqual(warehouse.active(), winner)

        recovered = warehouse.publish(winner, warehouse.build(winner, (SALES,), log=quiet))
        self.assertEqual(recovered.artifacts[SHARED], winner.artifacts[SHARED])
        self.assertNotEqual(recovered.artifacts[SALES], stale[SALES])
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
        self.assertEqual(candidate.keys(), self.base.artifacts.keys())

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
        recovered = reopened.publish(self.base, reopened.build(self.base, (SHARED,), log=quiet))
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
        recovered = reopened.publish(self.base, reopened.build(self.base, (SALES,), log=quiet))
        self.assertEqual(reopened.reader().release, recovered)

    def test_unverified_artifact_cannot_publish(self):
        invalid = dict(self.base.artifacts)
        invalid[SALES] = "missing_artifact"
        with self.assertRaisesRegex(PublicationError, "verification evidence"):
            self.warehouse.publish(self.base, invalid)
        self.assertEqual(self.warehouse.active(), self.base)


if __name__ == "__main__":
    unittest.main()
