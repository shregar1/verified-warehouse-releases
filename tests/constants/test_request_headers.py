"""Test request headers behavior.

Run these cases with python -m unittest tests.constants.test_request_headers.

Class:
    RequestHeadersTests: Exercise request headers behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from unittest import TestCase

from starlette.datastructures import Headers

from constants.request_headers import parse_headers
from tests.constants.abstraction import IConstantTest
from utilities.hmac import DeviceHMAC


class RequestHeadersTests(IConstantTest, TestCase):
    """Exercise request headers behavior.

    Attributes:
        None.

    Methods:
        test_only_standard_idempotency_header_is_recognized() (None): Verify that only standard idempotency header is recognized.

    Example:
        None.
    """

    def test_only_standard_idempotency_header_is_recognized(self):
        """Verify that only standard idempotency header is recognized.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        fields, error = parse_headers(
            Headers(
                {
                    "X-Reference-ID": "r",
                    "X-Device-Fingerprint": DeviceHMAC.from_env().issue(),
                    "Idempotency-Key": '"actual"',
                    "X-Idempotency-Key": "ignore",
                }
            )
        )
        self.assertIsNone(error)
        self.assertEqual(fields["idempotency_key"], "actual")
