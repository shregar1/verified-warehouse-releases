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

from abstractions.abstraction import request_id
from app import Application
from constants.warehouse.product import PRODUCTS
from scripts.client import ReferenceClient as TestClient
from scripts.demo import REPORT
from services.warehouse import Warehouse
from tests.utilities.abstraction import IUtilityTest
from utilities.tracing import RequestFilter


class TraceTests(IUtilityTest, unittest.TestCase):
    """Exercise trace behavior.

    Attributes:
        None.

    Methods:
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
