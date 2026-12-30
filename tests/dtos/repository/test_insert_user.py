"""Test insert user behavior.

Run these cases with python -m unittest tests.dtos.repository.test_insert_user.

Class:
    InsertUserTests: Exercise insert user behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from unittest import TestCase

from pydantic import ValidationError

from dtos.repository.accounts import InsertUser
from tests.dtos.repository.abstraction import IRepositoryDTOTest


class InsertUserTests(IRepositoryDTOTest, TestCase):
    """Exercise insert user behavior.

    Attributes:
        None.

    Methods:
        test_storage_record_cannot_accept_plaintext() (None): Verify that storage record cannot accept plaintext.

    Example:
        None.
    """

    def test_storage_record_cannot_accept_plaintext(self):
        """Verify that storage record cannot accept plaintext.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        row = dict(username="alice", role="reader", salt=b"salt", verifier=b"private")
        with self.assertRaises(ValidationError):
            InsertUser(**row, password="plaintext")
        self.assertEqual(
            InsertUser(**row).model_dump(), {"username": "alice", "role": "reader"}
        )
