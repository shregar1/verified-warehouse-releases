"""Test controller error behavior.

Run these cases with python -m unittest tests.exceptions.http.test_controller_error.

Class:
    ControllerErrorTests: Exercise controller error behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from unittest import TestCase

from exceptions.app import ApplicationError, RateLimited
from exceptions.http import ControllerError
from tests.exceptions.http.abstraction import IHTTPExceptionTest


class ControllerErrorTests(IHTTPExceptionTest, TestCase):
    """Exercise controller error behavior.

    Attributes:
        None.

    Methods:
        test_maps_retry_delay_and_protects_unknown_details() (None): Verify that maps retry delay and protects unknown details.

    Example:
        None.
    """

    def test_maps_retry_delay_and_protects_unknown_details(self):
        """Verify that maps retry delay and protects unknown details.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        error = ControllerError(RateLimited(retry_after=12))
        self.assertEqual(
            (error.status_code, error.headers), (429, {"Retry-After": "12"})
        )
        unknown = ControllerError(ApplicationError("internal data"))
        self.assertEqual(unknown.status_code, 500)
        self.assertNotIn("internal data", unknown.detail)
