"""Test demo behavior.

Run these cases with python -m unittest tests.scripts.test_demo.

Class:
    DemoTests: Exercise demo behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

import io
import sys
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts.demo import REPORT, main
from services.warehouse import Warehouse
from tests.scripts.abstraction import IScriptTest


class DemoTests(IScriptTest, TestCase):
    """Exercise demo behavior.

    Attributes:
        None.

    Methods:
        test_stale_candidate_is_rejected_and_recovery_survives_reopen() (None): Verify that stale candidate is rejected and recovery survives reopen.

    Example:
        None.
    """

    def test_stale_candidate_is_rejected_and_recovery_survives_reopen(self):
        """Verify that stale candidate is rejected and recovery survives reopen.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        with TemporaryDirectory() as directory:
            path = Path(directory) / "sample.duckdb"
            args = ["demo", "--db", str(path), "--scale", "0.01"]
            output = io.StringIO()
            with patch.object(sys, "argv", args), redirect_stdout(output):
                main()
            events = output.getvalue().splitlines()
            base = next(line.split()[1] for line in events if line.startswith("BASE "))
            latest = next(line.split()[1] for line in events if line.startswith("RECOVERED "))
            self.assertNotEqual(base, latest)
            self.assertIn(f"REJECTED base {base} was superseded", output.getvalue())
            self.assertIn(f"PINNED {base} monthly_rows=", output.getvalue())
            reopened = Warehouse(path, 0.01)
            try:
                self.assertEqual(reopened.active().id, latest)
                self.assertGreater(reopened.reader().count(REPORT), 0)
            finally:
                reopened.close()
