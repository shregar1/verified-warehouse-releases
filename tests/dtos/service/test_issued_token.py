"""Test issued token behavior.

Run these cases with python -m unittest tests.dtos.service.test_issued_token.

Class:
    IssuedTokenTests: Exercise issued token behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from unittest import TestCase

from dtos.service.accounts import IssuedToken
from tests.dtos.service.abstraction import IServiceDTOTest


class IssuedTokenTests(IServiceDTOTest, TestCase):
    """Exercise issued token behavior.

    Attributes:
        None.

    Methods:
        test_bearer_is_masked_until_explicitly_unwrapped() (None): Verify that bearer is masked until explicitly unwrapped.

    Example:
        None.
    """

    def test_bearer_is_masked_until_explicitly_unwrapped(self):
        """Verify that bearer is masked until explicitly unwrapped.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        result = IssuedToken(token="private-token", lifetime=25)
        self.assertNotIn("private-token", result.model_dump_json())
        self.assertNotIn("private-token", repr(result))
        self.assertEqual(result.token.get_secret_value(), "private-token")
