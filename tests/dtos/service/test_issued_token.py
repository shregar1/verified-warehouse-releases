from unittest import TestCase

from dtos.service.accounts import IssuedToken
from tests.dtos.service.abstraction import IServiceDTOTest


class IssuedTokenTests(IServiceDTOTest, TestCase):
    def test_bearer_is_masked_until_explicitly_unwrapped(self):
        result = IssuedToken(token="private-token", lifetime=25)
        self.assertNotIn("private-token", result.model_dump_json())
        self.assertNotIn("private-token", repr(result))
        self.assertEqual(result.token.get_secret_value(), "private-token")
