"""Test tracing behavior.

Run these cases with python -m unittest tests.utilities.test_tracing.

Class:
    TraceTests: Exercise trace behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

import logging
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from abstractions.abstraction import ILayer, configure_layer_logging, request_id
from app import Application
from constants.warehouse.product import PRODUCTS
from scripts.client import ReferenceClient as TestClient
from scripts.demo import REPORT
from services.warehouse import Warehouse
from startup import _ServiceFormatter
from tests.utilities.abstraction import IUtilityTest
from utilities.tracing import RequestFilter


class TraceTests(IUtilityTest, unittest.TestCase):
    """Exercise trace behavior.

    Attributes:
        None.

    Methods:
        test_service_trace_format() (None): Keep complete stage events and timestamps on the direct logging path.
        test_correlation_rollback_retry_and_redaction() (None): Verify that correlation rollback retry and redaction.

    Example:
        None.
    """

    def test_correlation_rollback_retry_and_redaction(self):
        """Verify that correlation rollback retry and redaction.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        with TemporaryDirectory() as folder:
            w = Warehouse(Path(folder)/"test.duckdb", 0.01)
            try:
                base = w.publish(w.build(w.active(), ()))
                secret = "do-not-log-this-secret"
                with TestClient(Application(w, "read", secret), raise_server_exceptions=False,
                                headers={"Authorization": "Bearer " + secret}) as client:
                    with self.assertLogs(level="INFO") as log:
                        handler = logging.getLogger().handlers[0]
                        handler.addFilter(RequestFilter())
                        broken = replace(PRODUCTS[REPORT], reference="SELECT 1 AS incorrect")
                        with patch.dict(PRODUCTS, {REPORT: broken}):
                            error = client.post("/refresh", json={"products": [REPORT]})
                        self.assertEqual(error.status_code, 500)
                        self.assertEqual(w.active().id, base.id)
                        ok = client.post("/refresh", json={"products": [REPORT]})
                        self.assertEqual(ok.status_code, 200)
                        with patch.object(w, "active", side_effect=RuntimeError(secret)):
                            failure = client.get("/health")
                        self.assertEqual(failure.status_code, 500)
                        bad = client.post("/auth/login", json={"password": secret, "username": "unknown"})
                        self.assertEqual(bad.status_code, 401)
                    self.assertEqual(request_id.get(), "-")
                    self.assertEqual(len({r.headers["x-request-id"] for r in [ok, error, failure, bad]}), 4)
                    def lines(response):
                        """Return lines.

                        Args:
                            response (Response): Response sent to the caller.

                        Returns:
                            Any: Lines result.

                        Raises:
                            None.
                        """
                        return "\n".join(r.getMessage() for r in log.records
                                         if r.urn == response.headers["x-transaction-urn"])
                    self.assertIn("stage=verify outcome=ContractError", lines(error))
                    self.assertNotIn("PUBLISHED", lines(error))
                    self.assertIn("stage=orchestrator.login event=starting parent=controller.login", lines(bad))
                    self.assertIn("stage=accounts.login event=starting parent=orchestrator.login", lines(bad))
                    self.assertIn("status=500", lines(failure))
                    self.assertEqual(lines(ok).count("REUSED "), 3)
                    self.assertIn("VERIFIED ", lines(ok))
                    self.assertIn("PUBLISHED ", lines(ok))
                    self.assertIn("stage=authorize", lines(ok))
                    for step in ("controller.refresh", "orchestrator.refresh", "refresh", "releases.build",
                                 "build_product", "verify", "warehouse.record"):
                        self.assertIn(f"stage={step} event=starting", lines(ok))
                        self.assertIn(f"stage={step} outcome=ok event=completed", lines(ok))
                    self.assertIn("stage=verify outcome=ContractError event=completed", lines(error))
                    self.assertIn("stage=repository.accounts.credentials event=starting parent=accounts.login", lines(bad))
                    self.assertNotIn(secret, "\n".join(log.output))
            finally:
                w.close()

    def test_service_trace_format(self):
        """Keep complete stage events and timestamps on the direct logging path.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        configure_layer_logging(direct_steps=True)
        self.addCleanup(configure_layer_logging)
        with self.assertLogs("test.service", level="INFO") as captured:
            with ILayer.step("test.service", "outer"):
                with ILayer.step("test.service", "inner"):
                    pass
        events = captured.records
        self.assertEqual(len(events), 4)
        self.assertEqual(len({record.urn for record in events}), 1)
        self.assertEqual(events[1].parent_step, "outer")
        self.assertIn("event=starting", events[1].getMessage())
        self.assertIn("event=completed", events[2].getMessage())
        self.assertIn("elapsed_ms=", events[2].getMessage())
        fast, reference = _ServiceFormatter(), logging.Formatter()
        for second, millis in ((100, 4), (100, 999), (101, 0), (100, 900)):
            events[0].created = second + millis / 1000
            events[0].msecs = millis
            self.assertEqual(fast.formatTime(events[0]), reference.formatTime(events[0]))
            self.assertEqual(fast.formatTime(events[0], "%H"), reference.formatTime(events[0], "%H"))
