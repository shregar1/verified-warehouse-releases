"""Test swagger behavior.

Run these cases with python -m unittest tests.scripts.test_swagger.

Class:
    SwaggerTests: Exercise swagger behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

import unittest
from unittest.mock import patch

from fastapi import Response
from fastapi.testclient import TestClient

from scripts.swagger import create_ui
from tests.scripts.abstraction import IScriptTest


class SwaggerTests(IScriptTest, unittest.TestCase):
    """Exercise swagger behavior.

    Attributes:
        None.

    Methods:
        test_pairing_and_expiry() (None): Verify that pairing and expiry.

    Example:
        None.
    """

    def test_pairing_and_expiry(self):
        """Verify that pairing and expiry.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        host = "127.0.0.1:9911"
        now = [0]
        from utilities.hmac import DeviceHMAC
        device = DeviceHMAC.from_env().issue()
        app = create_ui("private", host, "once", lambda: now[0], fingerprint=device)
        with TestClient(app, base_url="http://" + host) as client, patch("scripts.swagger.forward") as send:
            self.assertEqual(client.get("/openapi.json").status_code, 401)
            self.assertNotIn("private", client.get("/docs").text)
            code = {"X-Alpha-Code": "once"}
            self.assertEqual(client.post("/pair", headers={**code, "Origin": "https://example.org"}).status_code, 403)
            pair = client.post("/pair", headers=code)
            self.assertEqual(pair.status_code, 200)
            self.assertEqual(client.post("/pair", headers=code).status_code, 403)
            headers = {"X-Alpha-Session": pair.text, "X-Reference-ID": "swagger-test"}
            send.assert_not_called()
            send.return_value = Response("{}", headers={"x-request-id": "id"})
            response = client.post("/refresh", headers=headers, content=b'{"products":["monthly_commercial_summary"]}')
            self.assertEqual(response.headers["x-request-id"], "id")
            send.assert_called_once_with("POST", "/refresh", b'{"products":["monthly_commercial_summary"]}', "Bearer private", {"X-Reference-ID": "swagger-test", "X-Device-Fingerprint": device})
            send.side_effect = OSError("private")
            failure = client.get("/release", headers=headers)
            self.assertEqual(failure.status_code, 502)
            self.assertNotIn("private", failure.text)
            now[0] = 3601
            self.assertEqual(client.get("/release", headers=headers).status_code, 401)
