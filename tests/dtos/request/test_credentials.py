"""Test credentials behavior.

Run these cases with python -m unittest tests.dtos.request.test_credentials.

Class:
    CredentialsTests: Exercise credentials behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from unittest import TestCase

from pydantic import ValidationError

from dtos.request.accounts import Credentials
from tests.dtos.request.abstraction import IRequestDTOTest


class CredentialsTests(IRequestDTOTest, TestCase):
    """Exercise credentials behavior.

    Attributes:
        None.

    Methods:
        test_credentials_cannot_select_a_role() (None): Verify that credentials cannot select a role.

    Example:
        None.
    """

    def test_credentials_cannot_select_a_role(self):
        """Verify that credentials cannot select a role.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        with self.assertRaises(ValidationError):
            Credentials(username="alice", password="local password", role="operator")
        self.assertNotIn(
            "local password",
            repr(Credentials(username="alice", password="local password")),
        )
