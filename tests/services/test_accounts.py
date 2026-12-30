from unittest import TestCase
from unittest.mock import Mock, patch

from dtos.repository.accounts import InsertUser
from dtos.service.accounts import DeleteAccount, Register
from exceptions.app import SelfRemoval
from services.accounts import Accounts
from tests.services.abstraction import IServiceTest


class AccountsTests(IServiceTest, TestCase):
    def test_password_stops_at_service_boundary(self):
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
        repo = Mock()
        with self.assertRaises(SelfRemoval):
            Accounts("unused", repository=repo).remove(
                DeleteAccount(actor="alice", target="alice")
            )
        repo.remove.assert_not_called()
