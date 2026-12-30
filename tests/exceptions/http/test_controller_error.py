from unittest import TestCase

from exceptions.app import ApplicationError, RateLimited
from exceptions.http import ControllerError
from tests.exceptions.http.abstraction import IHTTPExceptionTest


class ControllerErrorTests(IHTTPExceptionTest, TestCase):
    def test_maps_retry_delay_and_protects_unknown_details(self):
        error = ControllerError(RateLimited(retry_after=12))
        self.assertEqual(
            (error.status_code, error.headers), (429, {"Retry-After": "12"})
        )
        unknown = ControllerError(ApplicationError("internal data"))
        self.assertEqual(unknown.status_code, 500)
        self.assertNotIn("internal data", unknown.detail)
