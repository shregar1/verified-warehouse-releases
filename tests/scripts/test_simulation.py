"""Test simulation behavior.

Run these cases with python -m unittest tests.scripts.test_simulation.

Class:
    SimulationTests: Exercise simulation behavior.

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
from unittest.mock import patch

from scripts.demo import REPORT, SHARED
from scripts.simulation import SimulationRunner, refreshes, simulation_client
from tests.scripts.abstraction import IScriptTest


class SimulationTests(IScriptTest, unittest.TestCase):
    """Exercise simulation behavior.

    Attributes:
        None.

    Methods:
        test_seed_replays_generated_targets() (None): Verify that seed replays generated targets.
        test_unnecessary_upstream_rebuild_fails_the_repeat_case() (None): Verify that unnecessary upstream rebuild fails the repeat case.

    Example:
        None.
    """

    def test_seed_replays_generated_targets(self):
        """Verify that seed replays generated targets.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        cases = list(refreshes("42"))
        self.assertEqual(cases, list(refreshes("42")))
        self.assertNotEqual(cases, list(refreshes("43")))
        self.assertEqual([targets for _, targets in cases[:2]], [[REPORT], [REPORT]])

    def test_unnecessary_upstream_rebuild_fails_the_repeat_case(self):
        """Verify that unnecessary upstream rebuild fails the repeat case.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        output = io.StringIO()
        with simulation_client() as client, redirect_stdout(output):
            request = client.request

            def overbuild(method, path, **kwargs):
                """Return overbuild.

                Args:
                    method (str): HTTP verb for the operation.
                    path (str | Path): Location of the target resource.
                    kwargs (dict): Additional keyword arguments.

                Returns:
                    Any: Overbuild result.

                Raises:
                    None.
                """
                if path == "/refresh" and kwargs["json"] == {"products": [REPORT]}:
                    kwargs["json"] = {"products": [SHARED]}
                return request(method, path, **kwargs)

            with patch.object(client, "request", side_effect=overbuild):
                self.assertEqual(SimulationRunner(client).run("42"), 1)
        self.assertIn("FAIL repeat", output.getvalue())
        self.assertIn("rebuilt products", output.getvalue())
        self.assertIn(SHARED, output.getvalue())
