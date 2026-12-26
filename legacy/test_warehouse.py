from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
import subprocess
import sys
import unittest
from collections import defaultdict
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, BrokenBarrierError, Event
from types import MappingProxyType
from unittest.mock import patch

import duckdb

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

    def test_contract_upgrade_rebuilds_impacted_products(self):
        warehouse = self.warehouse
        product = PRODUCTS[SHARED]
        with patch.dict(PRODUCTS, {SHARED: replace(product, contract=product.contract + 1)}):
            upgraded = warehouse.publish(warehouse.build(self.base, (), log=quiet))

        for name in PRODUCTS:
            self.assertNotEqual(upgraded.artifacts[name], self.base.artifacts[name])
        self.assertEqual(warehouse.active(), upgraded)

    def test_reader_samples_pinned_schema_after_contract_change(self):
        warehouse = self.warehouse
        pinned = warehouse.reader()
        expected = pinned.sample(REPORT)
        product = PRODUCTS[REPORT]
        changed = replace(
            product,
            contract=product.contract + 1,
            grain=("report_month",),
            sql=product.sql.replace("SELECT month, coalesce", "SELECT month AS report_month, coalesce"),
            reference=product.reference.replace("SELECT month, sum(net)", "SELECT month AS report_month, sum(net)"),
        )
        with patch.dict(PRODUCTS, {REPORT: changed}):
            warehouse.publish(warehouse.build(self.base, (), log=quiet))
            self.assertEqual(warehouse.reader().sample(REPORT), expected)
            self.assertEqual(pinned.sample(REPORT), expected)

    def test_contract_rejects_independent_schema_and_grain_faults(self):
        warehouse = self.warehouse
        original = PRODUCTS[SALES]
        mutations = (
            ("schema mismatch", "SELECT * EXCLUDE (net) FROM ({sql})"),
            ("duplicate or null grain", "SELECT * FROM ({sql}) UNION ALL SELECT * FROM ({sql})"),
            ("duplicate or null grain", "SELECT * REPLACE (NULL::DATE AS order_date) FROM ({sql})"),
            ("raw-source reconciliation", "SELECT * FROM ({sql}) LIMIT 1"),
        )
        for expected, wrapper in mutations:
            with self.subTest(wrapper=wrapper):
                broken = replace(original, sql=wrapper.format(sql=original.sql))
                with patch.dict(PRODUCTS, {SALES: broken}):
                    with self.assertRaisesRegex(ContractError, expected):
                        warehouse.build(self.base, (SALES,), log=quiet)
                self.assertEqual(warehouse.reader().release, self.base)
        with warehouse.connection() as connection:
            self.assertEqual(connection.execute("SELECT count(*) FROM verified_artifact").fetchone(),
                             (len(PRODUCTS),))

    def test_missing_verified_table_cannot_publish(self):
        warehouse = self.warehouse
        candidate = warehouse.build(self.base, (SALES,), log=quiet)
        with warehouse.connection() as connection:
            connection.execute(f"DROP TABLE {candidate.artifacts[SALES]}")
        with self.assertRaisesRegex(PublicationError, "artifact is missing"):
            warehouse.publish(candidate)
        self.assertEqual(warehouse.reader().release, self.base)

    def test_missing_base_table_rebuilds_its_descendants(self):
        warehouse = self.warehouse
        with warehouse.connection() as connection:
            connection.execute(f"DROP TABLE {self.base.artifacts[SALES]}")
        repaired = warehouse.publish(warehouse.build(self.base, (), log=quiet))
        self.assertNotEqual(repaired.artifacts[SALES], self.base.artifacts[SALES])
        self.assertNotEqual(repaired.artifacts[REPORT], self.base.artifacts[REPORT])
        self.assertEqual(repaired.artifacts[SHARED], self.base.artifacts[SHARED])
        self.assertGreater(warehouse.reader().count(SALES), 0)

    def test_invalid_dependency_graph_does_not_stage_artifacts(self):
        warehouse = self.warehouse
        original = PRODUCTS[SHARED]
        for dependency in (REPORT, "unknown"):
            with self.subTest(dependency=dependency):
                with patch.dict(PRODUCTS, {SHARED: replace(original, dependencies=(dependency,))}):
                    with self.assertRaisesRegex(ValueError, "Cycle or unknown dependency"):
                        warehouse.build(self.base, (SALES,), log=quiet)
        with warehouse.connection() as connection:
            self.assertEqual(
                connection.execute("SELECT count(*) FROM verified_artifact").fetchone(),
                (len(PRODUCTS),),
            )
        self.assertEqual(warehouse.active(), self.base)

    def test_process_exit_on_both_sides_of_publication_commit(self):
        child = """
import os
import sys
from contextlib import contextmanager
from unittest.mock import patch

import duckdb
import warehouse
from demo import SALES

db = warehouse.Warehouse(sys.argv[1], .01)
candidate = db.build(db.active(), (SALES,), log=lambda _: None)
original = warehouse.transaction

@contextmanager
def crash(connection):
    with original(connection):
        yield
        if sys.argv[2] == "before":
            os._exit(42)
    os._exit(42)

with patch("warehouse.transaction", crash):
    db.publish(candidate)
"""
        for timing, expected_releases in (("before", 1), ("after", 2)):
            with self.subTest(timing=timing):
                process = subprocess.run(
                    [sys.executable, "-c", child, str(self.path), timing], timeout=30
                )
                self.assertEqual(process.returncode, 42)
                reopened = Warehouse(self.path, 0.01)
                reader = reopened.reader()
                with reopened.connection() as connection:
                    self.assertEqual(
                        connection.execute("SELECT count(*) FROM release").fetchone(),
                        (expected_releases,),
                    )
                self.assertEqual(reader.release == self.base, timing == "before")
                for name in PRODUCTS:
                    self.assertGreater(reader.count(name), 0)

    def test_concurrent_reader_sessions_remain_consistent(self):
        warehouse = self.warehouse
        ready = Barrier(5)
        stop = Event()

        def read_until_done():
            try:
                pinned = warehouse.reader()
                expected = pinned.sample(REPORT)
                ready.wait(timeout=10)
            except BaseException:
                ready.abort()
                raise
            reads = 0
            while not stop.is_set():
                self.assertEqual(pinned.release, self.base)
                self.assertEqual(pinned.sample(REPORT), expected)
                current = warehouse.reader()
                self.assertEqual(current.release.artifacts.keys(), PRODUCTS.keys())
                self.assertEqual(current.sample(REPORT), expected)
                with warehouse.connection() as connection:
                    catalog = warehouse._artifact_catalog(connection, current.release.artifacts)
                for name, artifact in current.release.artifacts.items():
                    expected_inputs = {
                        dep: current.release.artifacts[dep] for dep in PRODUCTS[name].dependencies
                    }
                    self.assertEqual(json.loads(catalog[artifact][3]), expected_inputs)
                reads += 1
            return reads

        with ThreadPoolExecutor(max_workers=4) as pool:
            readers = [pool.submit(read_until_done) for _ in range(4)]
            try:
                ready.wait(timeout=10)
                release = self.base
                for _ in range(6):
                    release = warehouse.publish(warehouse.build(release, (SALES,), log=quiet))
            except BrokenBarrierError:
                for reader in readers:
                    error = reader.exception(timeout=10)
                    if error is not None and not isinstance(error, BrokenBarrierError):
                        raise error
                raise
            finally:
                stop.set()
            for reader in readers:
                self.assertGreater(reader.result(timeout=10), 0)
        self.assertEqual(warehouse.active(), release)
        with warehouse.connection() as connection:
            self.assertEqual(connection.execute("SELECT count(*) FROM release").fetchone(), (7,))

    def test_duckdb_memory_exhaustion_leaves_release_readable(self):
        warehouse = self.warehouse
        with warehouse.connection() as connection:
            limit, = connection.execute("SELECT current_setting('memory_limit')").fetchone()
            connection.execute("SET memory_limit = '2MB'")
            try:
                with self.assertRaises(duckdb.OutOfMemoryException):
                    warehouse.build(self.base, (SHARED,), log=quiet)
            finally:
                connection.execute("SET memory_limit = ?", [limit])
            self.assertEqual(connection.execute("SELECT count(*) FROM verified_artifact").fetchone(),
                             (len(PRODUCTS),))
        self.assertEqual(warehouse.reader().release, self.base)
        retry = warehouse.publish(warehouse.build(self.base, (SHARED,), log=quiet))
        self.assertEqual(warehouse.active(), retry)

    def test_all_months_match_an_independent_python_oracle(self):
        expected = defaultdict(lambda: [0, 0, 0])
        with self.warehouse.connection() as connection:
            order_months = {
                key: date.replace(day=1)
                for key, date in connection.execute("SELECT o_orderkey, o_orderdate FROM orders").fetchall()
            }
            raw = connection.execute("""
                SELECT l_orderkey, l_extendedprice, l_discount, l_shipdate, l_receiptdate, l_commitdate
                FROM lineitem
            """).fetchall()
            for order, price, discount, ship_date, receipt, commit in raw:
                expected[order_months[order]][0] += price * (1 - discount)
                shipped = expected[ship_date.replace(day=1)]
                shipped[1] += 1
                shipped[2] += receipt <= commit

            table = self.base.artifacts[REPORT]
            actual = {
                month: [net, shipped, on_time]
                for month, net, shipped, on_time in connection.execute(f"SELECT * FROM {table}").fetchall()
            }
        self.assertEqual(actual, dict(expected))


if __name__ == "__main__":
    unittest.main()
