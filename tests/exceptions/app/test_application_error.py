"""Test application error behavior.

Run these cases with python -m unittest tests.exceptions.app.test_application_error.

Class:
    ApplicationErrorTests: Exercise application error behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from unittest import TestCase

from exceptions.app import RateLimited, ReplayMismatch
from tests.exceptions.app.abstraction import IAppExceptionTest


class ApplicationErrorTests(IAppExceptionTest, TestCase):
    """Exercise application error behavior.

    Attributes:
        None.

    Methods:
        test_retry_is_specific_to_the_failure() (None): Verify that retry is specific to the failure.

    Example:
        None.
    """

    def test_retry_is_specific_to_the_failure(self):
        """Verify that retry is specific to the failure.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        self.assertEqual(RateLimited(retry_after=12).retry_after, 12)
        self.assertIsNone(ReplayMismatch().retry_after)
        self.assertEqual(ReplayMismatch().key, "IDEMPOTENCY_PAYLOAD_MISMATCH")
