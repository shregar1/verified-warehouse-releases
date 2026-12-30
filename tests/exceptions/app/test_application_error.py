from unittest import TestCase

from exceptions.app import RateLimited, ReplayMismatch
from tests.exceptions.app.abstraction import IAppExceptionTest


class ApplicationErrorTests(IAppExceptionTest, TestCase):
    def test_retry_is_specific_to_the_failure(self):
        self.assertEqual(RateLimited(retry_after=12).retry_after, 12)
        self.assertIsNone(ReplayMismatch().retry_after)
        self.assertEqual(ReplayMismatch().key, "IDEMPOTENCY_PAYLOAD_MISMATCH")
