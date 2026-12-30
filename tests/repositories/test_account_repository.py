"""Test account repository behavior.

Run these cases with python -m unittest tests.repositories.test_account_repository.

Class:
    AccountRepositoryTests: Exercise account repository behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from dtos.repository.accounts import InsertSession, InsertUser, PasswordRecord
from repositories.accounts import AccountRepository
from tests.repositories.abstraction import IRepositoryTest


class AccountRepositoryTests(IRepositoryTest, TestCase):
    """Exercise account repository behavior.

    Attributes:
        None.

    Methods:
        test_session_expiry_and_deletion() (None): Verify that session expiry and deletion.

    Example:
        None.
    """

    def test_session_expiry_and_deletion(self):
        """Verify that session expiry and deletion.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        root = Path(self.enterContext(TemporaryDirectory()))
        repo = AccountRepository(root / "users.db")
        user = InsertUser(
            username="alice", role="operator", salt=b"salt", verifier=b"hash"
        )
        self.assertEqual(repo.create(user), 1)
        self.assertEqual(repo.create(user), 0)
        stored = repo.credentials("alice")
        self.assertIsInstance(stored, PasswordRecord)
        self.assertEqual(stored.verifier, user.verifier)
        command = InsertSession(
            digest=b"token-digest", user_id=stored.user_id, issued_at=20, expires_at=30
        )
        self.assertEqual(repo.issue(command), 1)
        self.assertEqual(repo.session(command.digest, 29).role, "operator")
        self.assertIsNone(repo.session(command.digest, 30))
        repo.remove("alice")
        self.assertIsNone(repo.session(command.digest, 29))
        self.assertEqual(repo.issue(command), 0)
