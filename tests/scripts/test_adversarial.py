"""Test adversarial behavior.

Run these cases with python -m unittest tests.scripts.test_adversarial.

Class:
    AdversarialTests: Exercise adversarial behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

import io
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scripts import adversarial
from tests.scripts.abstraction import IScriptTest


class AdversarialTests(IScriptTest, unittest.TestCase):
    """Exercise adversarial behavior.

    Attributes:
        None.

    Methods:
        test_batch_records_failure_and_continues() (None): Verify that batch records failure and continues.
        test_zero_exit_with_truncated_log_is_a_failure() (None): Verify that zero exit with truncated log is a failure.
        test_parent_reports_failed_suite_even_when_simulations_pass() (None): Verify that parent reports failed suite even when simulations pass.

    Example:
        None.
    """

    def test_batch_records_failure_and_continues(self):
        """Verify that batch records failure and continues.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        def simulate(folder, seed):
            """Simulate test adversarial.

            Args:
                folder (Path): Directory containing the operation’s files.
                seed (Any): Seed for a repeatable simulation.

            Returns:
                tuple: Simulate result.

            Raises:
                None.
            """
            if seed == 1:
                return (seed, 1, 0, 0, 0, "FAIL"), ()
            return (seed, 0, 102, 20, 1, "PASS"), (("monthly_commercial_summary",),)

        with (
            TemporaryDirectory() as tmp,
            patch.object(adversarial, "SEEDS", range(1, 3)),
            patch.object(adversarial, "simulate", side_effect=simulate),
            redirect_stdout(io.StringIO()),
        ):
            folder = Path(tmp)
            self.assertFalse(adversarial.batch(folder))
            results = (folder / "results.csv").read_text()
            self.assertIn("1,1,0,0,0,FAIL", results)
            self.assertIn("2,0,102,20,1,PASS", results)

    def test_zero_exit_with_truncated_log_is_a_failure(self):
        """Verify that zero exit with truncated log is a failure.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        with TemporaryDirectory() as tmp, patch.object(adversarial, "execute", return_value=0):
            folder = Path(tmp)
            (folder / "42.log").write_text("Replay with SIMULATION_SEED=42 make simulation\n")
            row, sequence = adversarial.simulate(folder, 42)
            self.assertEqual(row[-1], "FAIL")
            self.assertFalse(sequence)

    def test_parent_reports_failed_suite_even_when_simulations_pass(self):
        """Verify that parent reports failed suite even when simulations pass.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        with (
            TemporaryDirectory() as tmp,
            patch.object(adversarial, "mkdtemp", return_value=tmp),
            patch.object(adversarial, "execute", side_effect=[1, 0]),
            patch.object(adversarial, "batch", return_value=True) as batch,
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(adversarial.main(), 1)
            batch.assert_called_once_with(Path(tmp).resolve())
