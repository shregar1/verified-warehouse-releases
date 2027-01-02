"""Test warehouse behavior.

Run these cases with python -m unittest tests.services.test_warehouse.

Class:
    WarehouseTests: Exercise warehouse behavior.

Method:
    None.

Var:
    HERE (Any): Project root used to launch child processes.

Example:
    None.
"""

import duckdb
import gc
import json
import subprocess
import sys
import unittest
from collections import defaultdict
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, BrokenBarrierError, Event, Semaphore
from types import MappingProxyType
from unittest.mock import Mock, patch
from weakref import WeakKeyDictionary

from constants.warehouse.product import PRODUCTS
from exceptions.warehouse import ContractError, PublicationError, StaleRelease
from repositories.warehouse.database import transaction
from scripts.demo import REPORT, SALES, SHARED
from services.warehouse import Warehouse
from tests.services.abstraction import IServiceTest

HERE = Path(__file__).resolve().parents[2]  # child processes import the project from here, wherever the suite was started


class WarehouseTests(IServiceTest, unittest.TestCase):
    """Exercise warehouse behavior.

    Attributes:
        None.

    Methods:
        setUp() (None): Prepare isolated fixtures for each test.
        reopen() (Any): Return reopen for WarehouseTests.
        test_stale_dependency_race_recovers_and_reader_stays_pinned() (None): Verify that stale dependency race recovers and reader stays pinned.
        test_independent_squads_have_concurrent_transactions() (None): Verify that independent squads have concurrent transactions.
        test_failed_contract_keeps_previous_release() (None): Verify that failed contract keeps previous release.
        test_interrupted_build_recovers_after_reopen() (None): Verify that interrupted build recovers after reopen.
        test_process_exit_before_publish_keeps_previous_release() (None): Verify that process exit before publish keeps previous release.
        test_unverified_artifact_cannot_publish() (None): Verify that unverified artifact cannot publish.
        test_invalid_scale_never_opens_database() (None): Verify that invalid scale never opens database.
        test_competing_publishers_have_one_winner() (None): Verify that competing publishers have one winner.
        test_failure_after_pointer_update_rolls_back_release() (None): Verify that failure after pointer update rolls back release.
        test_contract_upgrade_rebuilds_impacted_products() (None): Verify that contract upgrade rebuilds impacted products.
        test_contract_changes_with_every_part_of_a_definition() (None): Verify that contract changes with every part of a definition.
        test_reader_samples_pinned_schema_after_contract_change() (None): Verify that reader samples pinned schema after contract change.
        test_contract_rejects_independent_schema_and_grain_faults() (None): Verify that contract rejects independent schema and grain faults.
        test_partitioned_reconciliation_matches_multiset_difference() (None): Check ranges against exact multiset differences.
        test_partitioned_failure_keeps_published_release() (None): Check rollback after a late difference.
        test_missing_verified_table_cannot_publish() (None): Verify that missing verified table cannot publish.
        test_missing_base_table_rebuilds_its_descendants() (None): Verify that missing base table rebuilds its descendants.
        test_invalid_dependency_graph_does_not_stage_artifacts() (None): Verify that invalid dependency graph does not stage artifacts.
        test_process_exit_on_both_sides_of_publication_commit() (None): Verify that process exit on both sides of publication commit.
        test_concurrent_reader_sessions_remain_consistent() (None): Verify that concurrent reader sessions remain consistent.
        test_overlapping_pins_exclude_publication() (None): Concurrent lookups must block publication until both readers have pinned.
        test_failed_lookup_releases_publication_lock() (None): A failed lookup cannot block the next writer.
        test_duckdb_memory_exhaustion_leaves_release_readable() (None): Verify that duckdb memory exhaustion leaves release readable.
        test_all_months_match_an_independent_python_oracle() (None): Verify that all months match an independent python oracle.
        test_prune_keeps_what_a_release_or_a_reader_holds() (None): Verify that prune keeps what a release or a reader holds.
        test_prune_drops_what_a_failed_build_left() (None): Verify that prune drops what a failed build left.
        test_prune_frees_the_reader_of_a_failed_request() (None): Verify that prune frees the reader of a failed request.
        test_reader_publish_and_prune_hold_the_publication_lock_throughout() (None): Verify that reader publish and prune hold the publication lock throughout.
        test_storage_stops_growing_under_refresh_and_prune() (None): Verify that storage stops growing under refresh and prune.
        test_declared_products_can_change_between_releases() (None): Verify that declared products can change between releases.
        test_failed_commit_ends_the_process_and_keeps_the_release() (None): Verify that failed commit ends the process and keeps the release.
        test_start_and_build_write_through_transaction() (None): Verify that start and build write through transaction.
        test_interrupted_begin_is_followed_by_rollback() (None): Verify that interrupted begin is followed by rollback.
        test_a_transaction_that_cannot_finish_ends_the_process() (None): Verify that a transaction that cannot finish ends the process.
        test_path_must_be_a_path() (None): Verify that path must be a path.
        test_rejects_an_unknown_product_and_a_changed_scale() (None): Verify that rejects an unknown product and a changed scale.
        test_demo_runs_from_a_fresh_database() (None): Verify that demo runs from a fresh database.
        test_second_process_cannot_open_an_owned_database() (None): Verify that second process cannot open an owned database.
        test_existing_warehouse_starts_without_the_tpch_extension() (None): Verify that existing warehouse starts without the tpch extension.
        test_readers_reuse_the_release_until_a_publication() (None): Verify that readers reuse the release until a publication.
        test_rejected_or_rolled_back_publication_keeps_readers_current() (None): Verify that rejected or rolled back publication keeps readers current.
        test_first_publication_reaches_a_refused_reader() (None): Verify that first publication reaches a refused reader.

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
        self.warehouse = Warehouse(self.path, 0.01)
        self.addCleanup(lambda: self.warehouse.close())
        empty = self.warehouse.active()
        self.base = self.warehouse.publish(self.warehouse.build(empty, ()))

    def reopen(self):
        """Return reopen for WarehouseTests.

        Args:
            None.

        Returns:
            Any: Warehouse returned to the caller.

        Raises:
            None.
        """
        self.warehouse.close()
        self.warehouse = Warehouse(self.path, 0.01)
        return self.warehouse

    def test_stale_dependency_race_recovers_and_reader_stays_pinned(self):
        """Verify that stale dependency race recovers and reader stays pinned.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        warehouse = self.warehouse
        pinned = warehouse.reader()
        previous_sales = pinned.sample(SALES)
        stale = warehouse.build(self.base, (SALES,))
        winner = warehouse.publish(warehouse.build(self.base, (SHARED,)))
        self.assertNotEqual(stale.artifacts[SHARED], winner.artifacts[SHARED])
        with self.assertRaises(StaleRelease):
            warehouse.publish(stale)
        late = warehouse.build(self.base, (SALES,))  # built after its base was replaced
        with self.assertRaises(StaleRelease):
            warehouse.publish(late)
        with self.assertRaises(StaleRelease):
            warehouse.publish(replace(late, base_id=None))  # as if built before the first release
        self.assertEqual(warehouse.active(), winner)

        mixed = dict(winner.artifacts)
        mixed[SALES] = stale.artifacts[SALES]
        with self.assertRaisesRegex(PublicationError, "inputs differ"):
            warehouse.publish(replace(stale, base_id=winner.id, artifacts=MappingProxyType(mixed)))
        self.assertEqual(warehouse.active(), winner)

        recovered = warehouse.publish(warehouse.build(winner, (SALES,)))
        self.assertEqual(recovered.artifacts[SHARED], winner.artifacts[SHARED])
        self.assertNotEqual(recovered.artifacts[SALES], stale.artifacts[SALES])
        self.assertNotEqual(recovered.artifacts[REPORT], winner.artifacts[REPORT])
        self.assertEqual(warehouse.reader().release, recovered)
        self.assertEqual(pinned.release, self.base)
        self.assertEqual(pinned.sample(SALES), previous_sales)
        self.assertGreater(pinned.count(REPORT), 0)

    def test_independent_squads_have_concurrent_transactions(self):
        """Verify that independent squads have concurrent transactions.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        gate = Barrier(2)
        met = []
        verify = self.warehouse._verify

        def synchronize(connection, name, artifact):
            """Return synchronize.

            Args:
                connection (Connection): Open database connection for this unit of work.
                name (Any): Name that identifies the requested item.
                artifact (str): Physical table holding a product version.

            Returns:
                Any: Synchronize result.

            Raises:
                None.
            """
            if name in (SALES, "daily_shipmode_performance"):
                gate.wait(timeout=10)
                met.append(self.warehouse.publish_lock.locked())
            return verify(connection, name, artifact)

        with patch.object(self.warehouse, "_verify", synchronize):
            candidate = self.warehouse.build(self.base, (SHARED,))
        self.assertEqual(met, [False, False])  # both were here at once, and a build does not lock readers out
        self.assertEqual(candidate.artifacts.keys(), self.base.artifacts.keys())

    def test_failed_contract_keeps_previous_release(self):
        """Verify that failed contract keeps previous release.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        sales = PRODUCTS[SALES]
        incorrect = replace(sales, sql=sales.sql.replace("sum(net) AS net", "sum(net) + 1 AS net"))
        with patch.dict(PRODUCTS, {SALES: incorrect}):
            with self.assertRaisesRegex(ContractError, "raw-source reconciliation"):
                self.warehouse.build(self.base, (SHARED,))
        self.assertEqual(self.warehouse.reader().release, self.base)

    def test_interrupted_build_recovers_after_reopen(self):
        """Verify that interrupted build recovers after reopen.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        def interrupt(message):
            """Process interrupt.

            Args:
                message (Any): Message associated with the operation.

            Returns:
                None.

            Raises:
                InterruptedError: Stopped after verifying the shared model.
            """
            event, _, product, _ = message.split(maxsplit=3)
            if event == "VERIFIED" and product == SHARED:
                raise InterruptedError("Stopped after verifying the shared model")

        with self.assertRaises(InterruptedError):
            self.warehouse.build(self.base, (SHARED,), log=interrupt)
        reopened = self.reopen()
        self.assertEqual(reopened.reader().release, self.base)
        recovered = reopened.publish(reopened.build(self.base, (SHARED,)))
        self.assertEqual(reopened.reader().release, recovered)
        self.assertNotEqual(self.base.artifacts[SHARED], recovered.artifacts[SHARED])

    def test_process_exit_before_publish_keeps_previous_release(self):
        """Verify that process exit before publish keeps previous release.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        child = """
import os
import sys
from scripts.demo import SALES
from services.warehouse import Warehouse

Warehouse._verify = lambda *_: os._exit(42)  # dies inside a build transaction, before its commit
warehouse = Warehouse(sys.argv[1], 0.01)
warehouse.build(warehouse.active(), (SALES,))
"""
        self.warehouse.close()
        process = subprocess.run([sys.executable, "-c", child, str(self.path)], cwd=HERE, timeout=30)
        self.assertEqual(process.returncode, 42)
        reopened = self.reopen()
        self.assertEqual(reopened.reader().release, self.base)
        recovered = reopened.publish(reopened.build(self.base, (SALES,)))
        self.assertEqual(reopened.reader().release, recovered)

    def test_unverified_artifact_cannot_publish(self):
        """Verify that unverified artifact cannot publish.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        candidate = self.warehouse.build(self.base, ())
        invalid = dict(candidate.artifacts, **{SALES: "missing_artifact"})
        with self.assertRaisesRegex(PublicationError, "verification evidence"):
            self.warehouse.publish(replace(candidate, artifacts=MappingProxyType(invalid)))
        extra = dict(candidate.artifacts, retired=candidate.artifacts[SALES])
        with self.assertRaisesRegex(PublicationError, "exactly the declared products"):
            self.warehouse.publish(replace(candidate, artifacts=MappingProxyType(extra)))
        self.assertEqual(self.warehouse.active(), self.base)

    def test_invalid_scale_never_opens_database(self):
        """Verify that invalid scale never opens database.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        path = self.path.with_name("invalid.duckdb")
        for scale in (0, -1, float("nan"), float("inf")):
            with self.subTest(scale=scale):
                with self.assertRaisesRegex(ValueError, "finite and positive"):
                    Warehouse(path, scale)
                self.assertFalse(path.exists())

    def test_competing_publishers_have_one_winner(self):
        """Verify that competing publishers have one winner.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        warehouse = self.warehouse
        candidates = [warehouse.build(self.base, (SALES,)) for _ in range(2)]
        gate = Barrier(2)

        def publish(candidate):
            """Publish test warehouse.

            Args:
                candidate (Candidate): Staged product versions awaiting publication.

            Returns:
                Any | None: Publish result.

            Raises:
                None.
            """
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
        """Verify that failure after pointer update rolls back release.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        warehouse = self.warehouse
        candidate = warehouse.build(self.base, (SALES,))

        @contextmanager
        def fail_before_commit(connection):
            """Return fail before commit.

            Args:
                connection (Connection): Open database connection for this unit of work.

            Returns:
                Iterator: Values yielded during fail before commit.

            Raises:
                InterruptedError: Stopped after updating the pointer.
            """
            with transaction(connection):
                yield
                raise InterruptedError("Stopped after updating the pointer")

        with patch("repositories.warehouse.database.transaction", fail_before_commit), self.assertLogs("warehouse", "INFO") as logs:
            for write in (lambda: warehouse.publish(candidate), warehouse.prune):  # prune would drop the candidate
                with self.assertRaises(InterruptedError):
                    write()

        self.assertNotIn("PUBLISHED", "\n".join(logs.output))
        self.assertNotIn("PRUNED", "\n".join(logs.output))
        self.assertEqual(sum("outcome=InterruptedError" in line for line in logs.output), 2)
        self.assertEqual(warehouse.reader().release, self.base)
        with warehouse.connection() as connection:
            self.assertEqual(connection.execute("SELECT count(*) FROM release").fetchone(), (1,))
        recovered = warehouse.publish(candidate)
        self.assertEqual(warehouse.reader().release, recovered)

    def test_contract_upgrade_rebuilds_impacted_products(self):
        """Verify that contract upgrade rebuilds impacted products.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        warehouse = self.warehouse
        product = PRODUCTS[SHARED]
        with patch.dict(PRODUCTS, {SHARED: replace(product, sql=product.sql + "\n")}):
            upgraded = warehouse.publish(warehouse.build(self.base, ()))

        for name in PRODUCTS:
            self.assertNotEqual(upgraded.artifacts[name], self.base.artifacts[name])
        self.assertEqual(warehouse.active(), upgraded)

    def test_contract_changes_with_every_part_of_a_definition(self):
        """Verify that contract changes with every part of a definition.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        product = PRODUCTS[REPORT]
        changes = {"sql": product.sql + " ", "reference": product.reference + " ",
                   "grain": product.grain + ("x",), "dependencies": product.dependencies + ("x",)}
        for part, value in changes.items():
            self.assertNotEqual(replace(product, **{part: value}).contract, product.contract, part)
        self.assertEqual(replace(product, owner="Another squad").contract, product.contract)

    def test_reader_samples_pinned_schema_after_contract_change(self):
        """Verify that reader samples pinned schema after contract change.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        warehouse = self.warehouse
        pinned = warehouse.reader()
        expected = pinned.sample(REPORT)
        product = PRODUCTS[REPORT]
        changed = replace(
            product,
            grain=("report_month",),
            sql=product.sql.replace("SELECT month, coalesce", "SELECT month AS report_month, coalesce")
            .replace("coalesce(shipped_lines, 0)::BIGINT", "(2 * coalesce(shipped_lines, 0))::BIGINT"),
            reference=product.reference.replace("SELECT month, sum(net)", "SELECT month AS report_month, sum(net)")
            .replace("sum(shipped)::BIGINT", "(2 * sum(shipped))::BIGINT"),
        )
        with patch.dict(PRODUCTS, {REPORT: changed}):
            warehouse.publish(warehouse.build(self.base, ()))
            self.assertNotEqual(warehouse.reader().sample(REPORT), expected)
            self.assertEqual(pinned.sample(REPORT), expected)

    def test_contract_rejects_independent_schema_and_grain_faults(self):
        """Verify that contract rejects independent schema and grain faults.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        warehouse = self.warehouse
        original = PRODUCTS[SALES]
        with warehouse.connection() as connection:
            tables = connection.execute("SELECT count(*) FROM duckdb_tables()").fetchone()
        mutations = (
            ("schema mismatch", "SELECT * EXCLUDE (net) FROM ({sql})"),
            ("schema mismatch", "SELECT * RENAME (net AS revenue) FROM ({sql})"),
            ("schema mismatch", "SELECT * REPLACE (net::DOUBLE AS net) FROM ({sql})"),
            ("duplicate or null grain", "SELECT * FROM ({sql}) UNION ALL SELECT * FROM ({sql})"),
            ("duplicate or null grain", "SELECT * REPLACE (NULL::DATE AS order_date) FROM ({sql})"),
            ("raw-source reconciliation", "SELECT * FROM ({sql}) LIMIT 1"),
            ("duplicate or null grain", "SELECT * FROM ({sql}) UNION ALL SELECT NULL, 'NOWHERE', 1, 0"),
            ("raw-source reconciliation",
             "SELECT * FROM ({sql}) UNION ALL SELECT DATE '1900-01-01', 'NOWHERE', 1, 0"),
        )
        for expected, wrapper in mutations:
            with self.subTest(wrapper=wrapper):
                broken = replace(original, sql=wrapper.format(sql=original.sql))
                with patch.dict(PRODUCTS, {SALES: broken}):
                    with self.assertRaisesRegex(ContractError, expected):
                        warehouse.build(self.base, (SALES,))
                self.assertEqual(warehouse.reader().release, self.base)
        with warehouse.connection() as connection:
            self.assertEqual(connection.execute("SELECT count(*) FROM verified_artifact").fetchone(),
                             (len(PRODUCTS),))
            self.assertEqual(connection.execute("SELECT count(*) FROM duckdb_tables()").fetchone(), tables)

    def test_partitioned_reconciliation_matches_multiset_difference(self):
        """Compare range checks with the original exact difference on hostile inputs.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        repo = self.warehouse.product_repository
        # With two rows per range the cuts are 3 and 5. Include both cuts, a
        # nullable value, duplicate references, and keys beyond either end.
        with self.warehouse.connection() as db, patch.object(repo, "_RECONCILE_ROWS", 2):
            db.execute("""
                CREATE TEMP TABLE business_rows AS
                SELECT * FROM (VALUES (1, 10), (2, NULL), (3, 30), (4, 40), (5, 50)) t(order_id, net)
            """)
            for change in (
                "SELECT * FROM business_rows ORDER BY order_id DESC",
                "SELECT * FROM business_rows WHERE order_id <> 5",
                "SELECT * FROM business_rows UNION ALL SELECT 0, 10",
                "SELECT * FROM business_rows UNION ALL SELECT 6, 10",
                "SELECT * FROM business_rows UNION ALL SELECT NULL, 10",
                "SELECT * FROM business_rows UNION ALL SELECT 2, NULL",
                "SELECT * FROM business_rows WHERE order_id <> 5 UNION ALL SELECT 1, 10",
                "SELECT order_id, coalesce(net, 0) AS net FROM business_rows",
                "SELECT order_id, CASE order_id WHEN 3 THEN 50 WHEN 5 THEN 30 ELSE net END AS net FROM business_rows",
            ):
                with self.subTest(change=change):
                    db.execute(f"CREATE OR REPLACE TEMP TABLE raw_reference AS {change}")
                    expected = db.execute("""
                        (SELECT * FROM business_rows EXCEPT ALL SELECT * FROM raw_reference)
                        UNION ALL
                        (SELECT * FROM raw_reference EXCEPT ALL SELECT * FROM business_rows)
                        LIMIT 1
                    """).fetchone()
                    self.assertEqual(repo.differs_from_reference(db, PRODUCTS[SHARED]), expected is not None)
            db.execute("DELETE FROM business_rows")
            self.assertTrue(repo.differs_from_reference(db, PRODUCTS[SHARED]))
            db.execute("DELETE FROM raw_reference")
            self.assertFalse(repo.differs_from_reference(db, PRODUCTS[SHARED]))

    def test_partitioned_failure_keeps_published_release(self):
        """Reject a corrupted last order without committing an artifact or its evidence.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        warehouse = self.warehouse
        original = PRODUCTS[SHARED]
        broken = replace(original, reference=f"""
            SELECT * REPLACE (
                CASE WHEN order_id = (SELECT max(l_orderkey) FROM lineitem)
                     THEN NULL ELSE net END AS net
            ) FROM ({original.reference})
        """)
        with patch.object(warehouse.product_repository, "_RECONCILE_ROWS", 20000), \
                patch.dict(PRODUCTS, {SHARED: broken}):
            with self.assertRaisesRegex(ContractError, "raw-source reconciliation"):
                warehouse.build(self.base, (SHARED,))
        self.assertEqual(warehouse.reader().release, self.base)
        with warehouse.connection() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM verified_artifact").fetchone(),
                             (len(PRODUCTS),))
            self.assertEqual(db.execute("""
                SELECT count(*) FROM duckdb_tables() WHERE starts_with(table_name, 'artifact_')
            """).fetchone(), (len(PRODUCTS),))

    def test_missing_verified_table_cannot_publish(self):
        """Verify that missing verified table cannot publish.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        warehouse = self.warehouse
        candidate = warehouse.build(self.base, (SALES,))
        with warehouse.connection() as connection:
            connection.execute(f"DROP TABLE {candidate.artifacts[SALES]}")
        with self.assertRaisesRegex(PublicationError, "artifact is missing"):
            warehouse.publish(candidate)
        self.assertEqual(warehouse.reader().release, self.base)

    def test_missing_base_table_rebuilds_its_descendants(self):
        """Verify that missing base table rebuilds its descendants.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        warehouse = self.warehouse
        with warehouse.connection() as connection:
            connection.execute(f"DROP TABLE {self.base.artifacts[SALES]}")
        repaired = warehouse.publish(warehouse.build(self.base, ()))
        self.assertNotEqual(repaired.artifacts[SALES], self.base.artifacts[SALES])
        self.assertNotEqual(repaired.artifacts[REPORT], self.base.artifacts[REPORT])
        self.assertEqual(repaired.artifacts[SHARED], self.base.artifacts[SHARED])
        self.assertGreater(warehouse.reader().count(SALES), 0)

    def test_invalid_dependency_graph_does_not_stage_artifacts(self):
        """Verify that invalid dependency graph does not stage artifacts.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        warehouse = self.warehouse
        original = PRODUCTS[SHARED]
        for dependency in (REPORT, "unknown"):
            with self.subTest(dependency=dependency):
                with patch.dict(PRODUCTS, {SHARED: replace(original, dependencies=(dependency,))}):
                    with self.assertRaisesRegex(ValueError, "Cycle or unknown dependency"):
                        warehouse.build(self.base, (SALES,))
        with warehouse.connection() as connection:
            self.assertEqual(
                connection.execute("SELECT count(*) FROM verified_artifact").fetchone(),
                (len(PRODUCTS),),
            )
        self.assertEqual(warehouse.active(), self.base)

    def test_process_exit_on_both_sides_of_publication_commit(self):
        """Verify that process exit on both sides of publication commit.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        child = """
import os
import sys
from contextlib import contextmanager
from unittest.mock import patch

import duckdb
from services import warehouse
from repositories.warehouse import database
from scripts.demo import SALES

db = warehouse.Warehouse(sys.argv[1], .01)
candidate = db.build(db.active(), (SALES,))
original = database.transaction

@contextmanager
def crash(connection):
    with original(connection):
        yield
        if sys.argv[2] == "before":
            os._exit(42)
    os._exit(42)

with patch("repositories.warehouse.database.transaction", crash):
    db.publish(candidate)
"""
        for timing, expected_releases in (("before", 1), ("after", 2)):
            with self.subTest(timing=timing):
                self.warehouse.close()
                process = subprocess.run(
                    [sys.executable, "-c", child, str(self.path), timing], cwd=HERE, timeout=30
                )
                self.assertEqual(process.returncode, 42)
                reopened = self.reopen()
                reader = reopened.reader()
                with reopened.connection() as connection:
                    self.assertEqual(
                        connection.execute("SELECT count(*) FROM release").fetchone(),
                        (expected_releases,),
                    )
                self.assertEqual(reader.release == self.base, timing == "before")
                for name in PRODUCTS:
                    self.assertGreater(reader.count(name), 0)

    def test_overlapping_pins_exclude_publication(self):
        """Concurrent lookups must block publication until both readers have pinned.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        warehouse = self.warehouse
        candidate = warehouse.build(self.base, (SALES,))
        ready, proceed = Barrier(3), Semaphore(0)
        active = warehouse.active

        def lookup():
            """Wait after looking up the manifest and before registering a pin.

            Args:
                None.

            Returns:
                Release: Manifest observed by the reader.

            Raises:
                None.
            """
            manifest = active()
            ready.wait(timeout=10)
            self.assertTrue(proceed.acquire(timeout=10))
            return manifest

        gate, writer_entered = warehouse._publication_gate, Event()

        @contextmanager
        def observe_writer():
            """Signal after the writer has blocked new lookups.

            Args:
                None.

            Returns:
                Iterator: Exclusive entry to the publication gate.

            Raises:
                None.
            """
            with gate:
                writer_entered.set()
                yield

        with ThreadPoolExecutor(4) as pool:
            try:
                with patch.object(warehouse, "active", lookup):
                    readers = [pool.submit(warehouse.reader) for _ in range(2)]
                    ready.wait(timeout=10)
                with patch.object(warehouse, "_publication_gate", observe_writer()):
                    publisher = pool.submit(warehouse.publish, candidate)
                    self.assertTrue(writer_entered.wait(timeout=5))
                later = pool.submit(warehouse.reader)
                proceed.release()
                done, pending = wait(readers, timeout=5, return_when=FIRST_COMPLETED)
                self.assertEqual((len(done), len(pending)), (1, 1))
                self.assertEqual(next(iter(done)).result().release, self.base)
                self.assertTrue(warehouse.publish_lock.locked())
                self.assertFalse(publisher.done())
                self.assertFalse(later.done())
            finally:
                proceed.release(2)
            pins = [reader.result(timeout=10) for reader in readers]
            release = publisher.result(timeout=10)
            self.assertEqual(later.result(timeout=10).release, release)
        warehouse.prune()
        self.assertEqual(warehouse.active(), release)
        for pin in pins:
            self.assertEqual(pin.release, self.base)
            self.assertGreater(pin.count(SALES), 0)

    def test_failed_lookup_releases_publication_lock(self):
        """A failed lookup cannot block the next writer.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        warehouse = self.warehouse
        with patch.object(warehouse, "active", side_effect=PublicationError("bad manifest")):
            with self.assertRaises(PublicationError):
                warehouse.reader()
        self.assertFalse(warehouse.publish_lock.locked())
        self.assertEqual(warehouse.prune(), 0)
        self.assertEqual(warehouse.reader().release, self.base)

    def test_concurrent_reader_sessions_remain_consistent(self):
        """Verify that concurrent reader sessions remain consistent.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        warehouse = self.warehouse
        ready = Barrier(5)
        stop = Event()

        def read_until_done():
            """Read until done.

            Args:
                None.

            Returns:
                Any: Reads returned to the caller.

            Raises:
                None.
            """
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
                    release = warehouse.publish(warehouse.build(release, (SALES,)))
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
        """Verify that duckdb memory exhaustion leaves release readable.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        warehouse, started = self.warehouse, []
        with warehouse.connection() as connection:
            limit, = connection.execute("SELECT current_setting('memory_limit')").fetchone()
            connection.execute("SET memory_limit = '16MB'")  # starts a product build, cannot verify it
            try:
                with self.assertRaises(duckdb.OutOfMemoryException):
                    warehouse.build(self.base, (SHARED,), log=started.append)
            finally:
                connection.execute("SET memory_limit = ?", [limit])
            self.assertTrue(started)  # a smaller limit fails a catalog query before any build begins
            self.assertEqual(connection.execute("SELECT count(*) FROM verified_artifact").fetchone(),
                             (len(PRODUCTS),))
        self.assertEqual(warehouse.reader().release, self.base)
        retry = warehouse.publish(warehouse.build(self.base, (SHARED,)))
        self.assertEqual(warehouse.active(), retry)

    def test_all_months_match_an_independent_python_oracle(self):
        """Verify that all months match an independent python oracle.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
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
                for month, net, shipped, on_time in connection.execute(f"SELECT month, booked_net, shipped_lines, on_time_lines FROM {table}").fetchall()
            }
        self.assertEqual(actual, dict(expected))

    def test_prune_keeps_what_a_release_or_a_reader_holds(self):
        """Verify that prune keeps what a release or a reader holds.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        warehouse = self.warehouse
        pinned = warehouse.reader()
        expected = pinned.sample(REPORT)
        with self.assertLogs("warehouse", "INFO") as logs:
            release = warehouse.publish(warehouse.build(self.base, (SHARED,)))
        self.assertIn(f"PUBLISHED {release.id} replacing {self.base.id}", "\n".join(logs.output))
        waiting = warehouse.build(release, (SALES,))

        with self.assertLogs("warehouse", "INFO") as logs:
            self.assertEqual(warehouse.prune(), 2)  # what the unpublished build created
        self.assertIn("PRUNED 2", "\n".join(logs.output))
        self.assertEqual(pinned.sample(REPORT), expected)
        with self.assertRaisesRegex(PublicationError, "missing"):
            warehouse.publish(waiting)
        self.assertEqual(warehouse.active(), release)

        del pinned
        self.assertEqual(warehouse.prune(), len(PRODUCTS))
        release = warehouse.publish(warehouse.build(release, ()))  # rebuilds nothing
        with self.assertLogs("warehouse", "INFO") as logs:
            self.assertEqual(warehouse.prune(), 0)  # only the record of the release before is left to remove
        self.assertIn("PRUNED 0", "\n".join(logs.output))
        with warehouse.connection() as connection:
            self.assertEqual(connection.execute("""
                SELECT (SELECT count(*) FROM duckdb_tables() WHERE table_name LIKE 'artifact\\_%' ESCAPE '\\'),
                       (SELECT count(*) FROM verified_artifact), (SELECT count(*) FROM release)
            """).fetchone(), (len(PRODUCTS), len(PRODUCTS), 1))
        self.assertEqual(warehouse.reader().release, release)
        for name in PRODUCTS:
            self.assertGreater(warehouse.reader().count(name), 0)
        with warehouse.connection() as connection:
            connection.execute("CREATE TABLE artifact_notes AS SELECT 1 AS x")  # not a name the coordinator gives
        self.assertEqual(warehouse.prune(), 0)

    def test_prune_drops_what_a_failed_build_left(self):
        """Verify that prune drops what a failed build left.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        report = PRODUCTS[REPORT]
        with patch.dict(PRODUCTS, {REPORT: replace(report, sql=f"SELECT * FROM ({report.sql}) LIMIT 1")}):
            with self.assertRaises(ContractError):
                self.warehouse.build(self.base, (SHARED,))
        self.assertEqual(self.warehouse.prune(), len(PRODUCTS) - 1)

    def test_prune_frees_the_reader_of_a_failed_request(self):
        """Verify that prune frees the reader of a failed request.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        def failed_request():
            """Process failed request.

            Args:
                None.

            Returns:
                None.

            Raises:
                RuntimeError: The read failed.
            """
            reader = self.warehouse.reader()  # noqa: F841 - pin through the traceback
            try:
                raise RuntimeError("the read failed")
            except RuntimeError as error:
                stored = error  # noqa: F841 - as a web framework does: the error holds this frame, and the frame holds the reader
            gc.collect()  # a collection while the request runs, as in a busy server, makes the cycle old garbage

        gc.disable()  # leaves that cycle for prune to collect
        self.addCleanup(gc.enable)
        failed_request()
        self.warehouse.publish(self.warehouse.build(self.base, (SHARED,)))
        self.assertEqual(self.warehouse.prune(), len(PRODUCTS))

    def test_reader_publish_and_prune_hold_the_publication_lock_throughout(self):
        """Verify that reader publish and prune hold the publication lock throughout.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        warehouse, locked = self.warehouse, []
        active, catalog = warehouse.active, warehouse._artifact_catalog
        candidate = warehouse.build(self.base, (SALES,))

        def observe():
            """Process observe.

            Args:
                None.

            Returns:
                None.

            Raises:
                None.
            """
            locked.append(warehouse.publish_lock.locked())

        class Pins(WeakKeyDictionary):
            """Provide a pins fixture for warehouse tests.

            Attributes:
                None.

            Methods:
                values(pins) (Any): Return values for Pins.

            Example:
                None.
            """

            def __setitem__(pins, key, value):
                """Process setitem for Pins.

                Args:
                    pins (Any): Live readers mapped to the artifact versions protected from pruning.
                    key (Any): Lookup key for the requested entry.
                    value (Any): Value to process.

                Returns:
                    None.

                Raises:
                    None.
                """
                observe()
                super().__setitem__(key, value)

            def values(pins):
                """Return values for Pins.

                Args:
                    pins (Any): Live readers mapped to the artifact versions protected from pruning.

                Returns:
                    Any: Values result for Pins.

                Raises:
                    None.
                """
                observe()
                return super().values()

        def observed_active():
            """Return observed active.

            Args:
                None.

            Returns:
                Any: Observed active result.

            Raises:
                None.
            """
            observe()
            return active()

        def observed_catalog(*arguments):
            """Return observed catalog.

            Args:
                arguments (tuple): Arguments.

            Returns:
                Any: Observed catalog result.

            Raises:
                None.
            """
            observe()
            return catalog(*arguments)

        @contextmanager
        def observed_transaction(connection):
            """Return observed transaction.

            Args:
                connection (Connection): Open database connection for this unit of work.

            Returns:
                Iterator: Values yielded during observed transaction.

            Raises:
                None.
            """
            with transaction(connection):
                yield
            observe()

        warehouse.pins = Pins()
        with (
            patch.object(warehouse, "active", observed_active),
            patch.object(warehouse, "_artifact_catalog", observed_catalog),
            patch("repositories.warehouse.database.transaction", observed_transaction),
        ):
            warehouse.reader()  # reads the active release, then pins it
            warehouse.publish(candidate)  # checks the tables and their evidence, then commits
            warehouse.prune()  # reads the active release, then the pins, then commits
        self.assertEqual(locked, [True] * 7)

    def test_storage_stops_growing_under_refresh_and_prune(self):
        """Verify that storage stops growing under refresh and prune.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        def used_blocks():
            """Return used blocks.

            Args:
                None.

            Returns:
                Any: Used blocks result.

            Raises:
                None.
            """
            with warehouse.connection() as connection:
                connection.execute("CHECKPOINT")
                return connection.execute("SELECT used_blocks FROM pragma_database_size()").fetchone()[0]

        release, used = self.base, []
        for _ in range(6):
            warehouse = self.reopen()
            release = warehouse.publish(warehouse.build(release, (SHARED,)))
            warehouse.prune()
            used.append(used_blocks())
        self.assertLessEqual(used[-1], used[1] + 2, used)

    def test_declared_products_can_change_between_releases(self):
        """Verify that declared products can change between releases.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        warehouse = self.warehouse
        remaining = {name: product for name, product in PRODUCTS.items() if name != REPORT}
        with patch.dict(PRODUCTS, remaining, clear=True):
            self.assertEqual(warehouse.prune(), 0)  # the active release still holds the removed product
            smaller = warehouse.publish(warehouse.build(self.base, ()))
            self.assertEqual(smaller.artifacts.keys(), remaining.keys())
        restored = warehouse.publish(warehouse.build(smaller, ()))
        self.assertEqual(restored.artifacts.keys(), PRODUCTS.keys())
        self.assertEqual(restored.artifacts[SALES], self.base.artifacts[SALES])
        self.assertGreater(warehouse.reader().count(REPORT), 0)

    def test_failed_commit_ends_the_process_and_keeps_the_release(self):
        """Verify that failed commit ends the process and keeps the release.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        child = """
import sys
from services.warehouse import Warehouse
from repositories.warehouse.database import transaction

warehouse = Warehouse(sys.argv[1], 0.01)
with warehouse.connection() as first, warehouse.connection() as second:
    first.execute("BEGIN")
    first.execute("INSERT INTO active_release (slot,id) VALUES (2, NULL)")
    with transaction(second):
        second.execute("INSERT INTO active_release (slot,id) VALUES (2, NULL), (3, NULL)")
        first.execute("COMMIT")  # the commit that transaction() sends next fails on the duplicate slot
"""
        self.warehouse.close()
        process = subprocess.run(
            [sys.executable, "-c", child, str(self.path)], cwd=HERE, capture_output=True, text=True, timeout=30
        )
        self.assertEqual(process.returncode, 70, process.stderr)
        self.assertIn("Failed to commit", process.stderr)
        self.assertTrue(Path(f"{self.path}.wal").exists())  # closing would have folded the log in
        self.assertEqual(self.reopen().reader().release, self.base)

    def test_start_and_build_write_through_transaction(self):
        """Verify that start and build write through transaction.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        for write in (lambda: Warehouse(self.path.with_name("other.duckdb"), 0.01),
                      lambda: self.warehouse.build(self.base, (SALES,))):
            with patch("repositories.warehouse.database.transaction", side_effect=InterruptedError), self.assertRaises(InterruptedError):
                write()

    def test_interrupted_begin_is_followed_by_rollback(self):
        """Verify that interrupted begin is followed by rollback.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        statements = []

        def execute(sql):
            """Execute test warehouse.

            Args:
                sql (Any): Sql.

            Returns:
                None.

            Raises:
                RuntimeError: Query interrupted.
            """
            statements.append(sql)
            if sql == "BEGIN":
                raise RuntimeError("Query interrupted")  # as DuckDB reports a Ctrl-C; the transaction may be open

        with self.assertRaisesRegex(RuntimeError, "Query interrupted"), transaction(Mock(execute=execute)):
            pass
        self.assertEqual(statements, ["BEGIN", "ROLLBACK"])

    def test_a_transaction_that_cannot_finish_ends_the_process(self):
        """Verify that a transaction that cannot finish ends the process.

        Args:
            None.

        Returns:
            None.

        Raises:
            duckdb.IOException: Could not write file.
        """
        class Interrupted(BaseException):
            """Stands in for KeyboardInterrupt, which would end the whole test run if this test failed.

            Attributes:
                None.

            Methods:
                None.

            Example:
                None.
            """

        def interrupt(*_event):
            """Process interrupt.

            Args:
                _event (tuple): Event.

            Returns:
                None.

            Raises:
                Interrupted: The operation reports interrupted.
            """
            raise Interrupted

        self.addCleanup(sys.settrace, sys.gettrace())
        for statement, error in (
            ("COMMIT", duckdb.TransactionException("Failed to commit")),
            ("COMMIT", RuntimeError("Query interrupted")),  # hides whether the commit failed
            ("COMMIT", Interrupted()),
            ("ROLLBACK", duckdb.FatalException("Failed to rollback transaction")),
        ):
            def execute(sql):
                """Execute test warehouse.

                Args:
                    sql (Any): Sql.

                Returns:
                    None.

                Raises:
                    None.
                """
                if sql == statement:
                    sys.settrace(interrupt)  # a Ctrl-C still pending: Python raises it on entering the next function
                    raise error

            with (
                self.subTest(statement=statement, error=error),
                patch("repositories.warehouse.database.os._exit", side_effect=SystemExit) as leave,
                self.assertRaises(SystemExit),
                transaction(Mock(execute=execute)),
            ):
                if statement == "ROLLBACK":
                    raise duckdb.IOException("Could not write file")
            leave.assert_called_once_with(70)

    def test_path_must_be_a_path(self):
        """Verify that path must be a path.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        with self.assertRaises(TypeError):
            Warehouse(None, 0.01)
        with self.assertRaisesRegex(ValueError, "path is required"):
            Warehouse("", 0.01)

    def test_rejects_an_unknown_product_and_a_changed_scale(self):
        """Verify that rejects an unknown product and a changed scale.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        with self.assertRaisesRegex(ValueError, "Unknown products"):
            self.warehouse.build(self.base, ("no_such_product",))
        with self.assertRaisesRegex(ValueError, "Existing data uses scale"):
            Warehouse(self.path, 0.02)

    def test_demo_runs_from_a_fresh_database(self):
        """Verify that demo runs from a fresh database.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        path = self.path.with_name("new") / "demo.duckdb"  # a fresh checkout has no .demo folder either
        command = [sys.executable, "-m", "scripts.demo", "--db", str(path), "--scale", "0.01"]
        process = subprocess.run(command, cwd=HERE, capture_output=True, text=True, timeout=120)
        self.assertEqual(process.returncode, 0, process.stderr)
        for event in ("START", "VERIFIED", "PUBLISHED", "REJECTED", "RECOVERED", "PRUNED", "PINNED"):
            self.assertIn(event, process.stdout)
        self.assertLess(process.stdout.index("PRUNED"), process.stdout.index("PINNED"))

    def test_second_process_cannot_open_an_owned_database(self):
        """Verify that second process cannot open an owned database.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        command = [sys.executable, "-c", "import sys; from services.warehouse import Warehouse; Warehouse(sys.argv[1], 0.01)",
                   str(self.path)]
        refused = subprocess.run(command, cwd=HERE, capture_output=True, text=True, timeout=30)
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("Conflicting lock", refused.stderr)
        self.warehouse.close()
        self.assertEqual(subprocess.run(command, cwd=HERE, timeout=30).returncode, 0)

    def test_existing_warehouse_starts_without_the_tpch_extension(self):
        """Verify that existing warehouse starts without the tpch extension.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        connect = duckdb.connect

        def offline(path, config):
            """Return offline.

            Args:
                path (str | Path): Location of the target resource.
                config (Any): Settings used to initialize the component.

            Returns:
                Any: Offline result.

            Raises:
                None.
            """
            unavailable = {"extension_directory": str(self.path.with_name("no-extensions")),
                           "custom_extension_repository": "http://127.0.0.1:9"}
            return connect(path, config=config | unavailable)

        with patch("repositories.warehouse.database.duckdb.connect", offline):
            reopened = self.reopen()
            with self.assertRaises(duckdb.IOException):
                reopened.storage.database.install_extension("tpch")
        self.assertEqual(reopened.reader().release, self.base)

    def test_readers_reuse_the_release_until_a_publication(self):
        """Verify that readers reuse the release until a publication.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        warehouse = self.warehouse
        first = warehouse.reader()
        with patch.object(warehouse, "active", side_effect=AssertionError("queried again")):
            self.assertEqual(warehouse.reader().release, self.base)
        published = warehouse.publish(warehouse.build(self.base, (SALES,)))
        self.assertEqual(warehouse.reader().release, published)
        self.assertEqual(first.release, self.base)

    def test_rejected_or_rolled_back_publication_keeps_readers_current(self):
        """Verify that rejected or rolled back publication keeps readers current.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        warehouse = self.warehouse
        warehouse.reader()
        stale = warehouse.build(self.base, (SALES,))
        winner = warehouse.publish(warehouse.build(self.base, (SHARED,)))
        warehouse.reader()
        with self.assertRaises(StaleRelease):
            warehouse.publish(stale)
        self.assertEqual(warehouse.reader().release, winner)
        candidate = warehouse.build(winner, (SALES,))
        replay = object()  # fails while being saved, after the pointer has moved inside the transaction
        with self.assertRaises(Exception):
            warehouse.publish(candidate, replay=replay)
        self.assertEqual(warehouse.reader().release, winner)

    def test_first_publication_reaches_a_refused_reader(self):
        """Verify that first publication reaches a refused reader.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        warehouse = Warehouse(self.path.with_name("fresh.duckdb"), 0.01)
        self.addCleanup(warehouse.close)
        with self.assertRaises(PublicationError):
            warehouse.reader()
        published = warehouse.publish(warehouse.build(warehouse.active(), ()))
        self.assertEqual(warehouse.reader().release, published)


if __name__ == "__main__":
    unittest.main()
