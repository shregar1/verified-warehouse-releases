"""Test refresh controller behavior.

Run these cases with python -m unittest tests.controllers.api.v1.test_refresh_controller.

Class:
    RefreshControllerTests: Exercise refresh controller behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from unittest import TestCase
from unittest.mock import Mock

from fastapi import Response

from abstractions.abstraction import request_fields
from controllers.api.v1.releases import RefreshController
from dtos.orchestrator.releases import RefreshInput, RefreshResult
from dtos.request.refresh import Refresh
from dtos.response.payloads import Release
from tests.controllers.api.v1.abstraction import IV1ControllerTest


class RefreshControllerTests(IV1ControllerTest, TestCase):
    """Exercise refresh controller behavior.

    Attributes:
        None.

    Methods:
        test_header_is_transport_only() (None): Verify that header is transport only.

    Example:
        None.
    """

    def test_header_is_transport_only(self):
        """Verify that header is transport only.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        flow = Mock()
        release = Release(id="r1", artifacts={"monthly": "v1"})
        for key, replayed, header in [
            (None, False, None),
            ("key", False, "false"),
            ("key", True, "true"),
        ]:
            with self.subTest(key=key, replayed=replayed):
                token = request_fields.set({"idempotency_key": key})
                try:
                    flow.execute.return_value = RefreshResult(
                        release=release, replayed=replayed
                    )
                    response = Response()
                    result = RefreshController(flow).handle(
                        Refresh(products=["monthly"]), response
                    )
                    flow.execute.assert_called_with(RefreshInput(products=("monthly",)))
                    self.assertEqual(result, release)
                    self.assertEqual(
                        response.headers.get("Idempotency-Replayed"), header
                    )
                finally:
                    request_fields.reset(token)
