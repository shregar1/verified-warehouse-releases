from unittest import TestCase

from pydantic import ValidationError

from dtos.request.refresh import Refresh


class RefreshTests(TestCase):
    def test_rejects_typos_and_limits(self):
        for value in (
            {"product": ["oops"]},
            {"products": ["abc"] * 33},
            {"products": ["x" * 65]},
        ):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                Refresh(**value)
        self.assertEqual(Refresh().products, [])
