"""Test accounts behavior.

Run these cases with python -m unittest tests.services.test_accounts.

Class:
    AccountsTests: Exercise accounts behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from unittest import TestCase
from unittest.mock import Mock, patch

from dtos.repository.accounts import InsertUser
from dtos.service.accounts import DeleteAccount, Register
from exceptions.app import SelfRemoval
from services.accounts import Accounts
from tests.services.abstraction import IServiceTest


class AccountsTests(IServiceTest, TestCase):
    """Exercise accounts behavior.

    Attributes:
        None.

    Methods:
        test_password_stops_at_service_boundary() (None): Verify that password stops at service boundary.
        test_self_removal_stops_before_storage() (None): Verify that self removal stops before storage.

    Example:
        None.
    """

    def test_password_stops_at_service_boundary(self):
        """Verify that password stops at service boundary.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        repo = Mock()
        service = Accounts("unused", repository=repo)
        with patch.object(service, "verifier", return_value=b"hash"):
            result = service.create(
                Register(username="alice", password="private password", role="reader")
            )
        (row,) = repo.create.call_args.args
        self.assertIsInstance(row, InsertUser)
        self.assertFalse(hasattr(row, "password"))
        self.assertEqual(row.verifier, b"hash")
        self.assertEqual(result.username, "alice")

    def test_self_removal_stops_before_storage(self):
        """Verify that self removal stops before storage.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        repo = Mock()
        with self.assertRaises(SelfRemoval):
            Accounts("unused", repository=repo).remove(
                DeleteAccount(actor="alice", target="alice")
            )
        repo.remove.assert_not_called()
