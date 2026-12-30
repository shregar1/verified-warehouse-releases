from unittest import TestCase

from pydantic import ValidationError

from dtos.request.accounts import Credentials
from tests.dtos.request.abstraction import IRequestDTOTest


class CredentialsTests(IRequestDTOTest, TestCase):
    def test_credentials_cannot_select_a_role(self):
        with self.assertRaises(ValidationError):
            Credentials(username="alice", password="local password", role="operator")
        self.assertNotIn(
            "local password",
            repr(Credentials(username="alice", password="local password")),
        )
