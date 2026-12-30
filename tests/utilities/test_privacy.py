"""Test privacy behavior.

Run these cases with python -m unittest tests.utilities.test_privacy.

Class:
    PrivacyTests: Exercise privacy behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from unittest import TestCase

from dtos.response.payloads import Product
from tests.utilities.abstraction import IUtilityTest
from utilities.privacy import sanitize


class PrivacyTests(IUtilityTest, TestCase):
    """Exercise privacy behavior.

    Attributes:
        None.

    Methods:
        test_nested_dto_samples_are_sanitized() (None): Verify that nested dto samples are sanitized.

    Example:
        None.
    """

    def test_nested_dto_samples_are_sanitized(self):
        """Verify that nested dto samples are sanitized.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        data = Product(
            product="monthly",
            release="r1",
            artifact="v1",
            rows=1,
            sample=[[{"password": "secret"}, "123-45-6789"]],
        )
        self.assertEqual(sanitize(data, "product")["sample"], [[{}, "[REDACTED]"]])
