"""Test logout input behavior.

Run these cases with python -m unittest tests.dtos.orchestrator.test_logout_input.

Class:
    LogoutInputTests: Exercise logout input behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from unittest import TestCase

from dtos.orchestrator.accounts import LogoutInput
from tests.dtos.orchestrator.abstraction import IOrchestratorDTOTest


class LogoutInputTests(IOrchestratorDTOTest, TestCase):
    """Exercise logout input behavior.

    Attributes:
        None.

    Methods:
        test_session_never_serializes() (None): Verify that session never serializes.

    Example:
        None.
    """

    def test_session_never_serializes(self):
        """Verify that session never serializes.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        actor = LogoutInput(session=b"private", external_expiry=80)
        self.assertEqual(actor.model_dump(), {"external_expiry": 80})
        self.assertNotIn("private", repr(actor))
