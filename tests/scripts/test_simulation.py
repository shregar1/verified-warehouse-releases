import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from scripts.demo import REPORT, SHARED
from scripts.simulation import SimulationRunner, refreshes, simulation_client
from tests.scripts.abstraction import IScriptTest


class SimulationTests(IScriptTest, unittest.TestCase):
    def test_seed_replays_generated_targets(self):
        cases = list(refreshes("42"))
        self.assertEqual(cases, list(refreshes("42")))
        self.assertNotEqual(cases, list(refreshes("43")))
        self.assertEqual([targets for _, targets in cases[:2]], [[REPORT], [REPORT]])

    def test_unnecessary_upstream_rebuild_fails_the_repeat_case(self):
        output = io.StringIO()
        with simulation_client() as client, redirect_stdout(output):
            request = client.request

            def overbuild(method, path, **kwargs):
                if path == "/refresh" and kwargs["json"] == {"products": [REPORT]}:
                    kwargs["json"] = {"products": [SHARED]}
                return request(method, path, **kwargs)

            with patch.object(client, "request", side_effect=overbuild):
                self.assertEqual(SimulationRunner(client).run("42"), 1)
        self.assertIn("FAIL repeat", output.getvalue())
        self.assertIn("rebuilt products", output.getvalue())
        self.assertIn(SHARED, output.getvalue())
