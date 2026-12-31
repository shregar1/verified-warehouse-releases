"""Run cache and export integration checks against real DuckDB snapshots.

Run python -m unittest tests.services.test_exports.

Class:
    ExportTests: Check publication isolation, SQL reuse and complete file contents.

Method:
    None.

Var:
    None.

Example:
    None.
"""

import csv
import duckdb
import json
from contextlib import closing, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts.demo import REPORT
from scripts.export import main
from services.warehouse import Warehouse
from tests.services.abstraction import IServiceTest


class ExportTests(IServiceTest, TestCase):
    """Exercise reads and offline exports across publication changes.

    Attributes:
        None.

    Methods:
        test_artifact_reads_and_exports() (None): Check cache keys, pins and all formats.

    Example:
        None.
    """

    def test_artifact_reads_and_exports(self):
        """Check cache keys, pins and all formats.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        root = Path(self.enterContext(TemporaryDirectory()))
        source = root / "warehouse.duckdb"
        with closing(Warehouse(source, 0.01)) as warehouse:
            release = warehouse.publish(warehouse.build(warehouse.active(), ()))
            previous = warehouse.reader()
            count = previous.count(REPORT)
            rows = previous.sample(REPORT)
            self.assertGreater(count, 3)
            self.assertEqual(len(rows), 3)
            rows.clear()
            other = warehouse.reader()
            with patch.object(other, "_read", side_effect=AssertionError("Unexpected query")):
                self.assertEqual(other.count(REPORT), count)
                self.assertEqual(len(other.sample(REPORT)), 3)
            updated = warehouse.publish(warehouse.build(release, (REPORT,)))
            self.assertNotEqual(release.artifacts[REPORT], updated.artifacts[REPORT])
            current = warehouse.reader()
            with patch.object(current, "_read", wraps=current._read) as query:
                self.assertEqual(current.count(REPORT), count)
                self.assertEqual(len(current.sample(REPORT)), 3)
                self.assertEqual(query.call_count, 2)
            warehouse.prune()
            # The old artifact remains available to its pinned reader for a full export.
            self.assertEqual(previous.export(REPORT, root / "pinned.csv"), count)
            self.assertEqual(previous.release.id, release.id)

        for extension in ("json", "csv", "parquet"):
            destination = root / f"summary's.{extension}"
            args = ["--db", str(source), REPORT, str(destination)]
            with redirect_stdout(StringIO()) as output:
                main(args)
            details = json.loads(output.getvalue())
            self.assertEqual(details["rows"], count)
            self.assertEqual(details["release"], updated.id)
            self.assertEqual(details["artifact"], updated.artifacts[REPORT])
            self.assertEqual(destination.stat().st_mode & 0o777, 0o600)
        with (root / "summary's.csv").open(newline="") as stream:
            csv_rows = list(csv.DictReader(stream))
        json_rows = json.loads((root / "summary's.json").read_text())
        with closing(duckdb.connect()) as check:
            parquet = check.read_parquet(str(root / "summary's.parquet"))
            self.assertEqual(parquet.count("*").fetchone()[0], count)
            self.assertEqual(set(parquet.columns), set(json_rows[0]))
            self.assertNotIn("urn", parquet.columns)
        self.assertEqual(len(csv_rows), count)
        self.assertEqual(len(json_rows), count)
        self.assertEqual(set(csv_rows[0]), set(json_rows[0]))
