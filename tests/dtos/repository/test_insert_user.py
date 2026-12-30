from unittest import TestCase

from pydantic import ValidationError

from dtos.repository.accounts import InsertUser
from tests.dtos.repository.abstraction import IRepositoryDTOTest


class InsertUserTests(IRepositoryDTOTest, TestCase):
    def test_storage_record_cannot_accept_plaintext(self):
        row = dict(username="alice", role="reader", salt=b"salt", verifier=b"private")
        with self.assertRaises(ValidationError):
            InsertUser(**row, password="plaintext")
        self.assertEqual(
            InsertUser(**row).model_dump(), {"username": "alice", "role": "reader"}
        )
