from unittest import TestCase

from dtos.response.payloads import Product
from tests.utilities.abstraction import IUtilityTest
from utilities.privacy import sanitize


class PrivacyTests(IUtilityTest, TestCase):
    def test_nested_dto_samples_are_sanitized(self):
        data = Product(
            product="monthly",
            release="r1",
            artifact="v1",
            rows=1,
            sample=[[{"password": "secret"}, "123-45-6789"]],
        )
        self.assertEqual(sanitize(data, "product")["sample"], [[{}, "[REDACTED]"]])
