"""Test refresh behavior.

Run these cases with python -m unittest tests.dtos.request.test_refresh.

Class:
    RefreshTests: Exercise refresh behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from unittest import TestCase

from pydantic import ValidationError

from dtos.request.refresh import Refresh
from tests.dtos.request.abstraction import IRequestDTOTest


class RefreshTests(IRequestDTOTest, TestCase):
    """Exercise refresh behavior.

    Attributes:
        None.

    Methods:
        test_rejects_typos_and_limits() (None): Verify that rejects typos and limits.

    Example:
        None.
    """

    def test_rejects_typos_and_limits(self):
        """Verify that rejects typos and limits.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        for value in (
            {"product": ["oops"]},
            {"products": ["abc"] * 33},
            {"products": ["x" * 65]},
        ):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                Refresh(**value)
        self.assertEqual(Refresh().products, [])
