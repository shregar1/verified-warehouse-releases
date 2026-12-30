from unittest import TestCase

from starlette.datastructures import Headers

from constants.request_headers import parse_headers
from tests.constants.abstraction import IConstantTest
from utilities.hmac import DeviceHMAC


class RequestHeadersTests(IConstantTest, TestCase):
    def test_only_standard_idempotency_header_is_recognized(self):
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
