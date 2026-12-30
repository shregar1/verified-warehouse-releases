"""Test probe behavior.

Run these cases with python -m unittest tests.scripts.test_probe.

Class:
    ProbeTests: Exercise probe behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

import io
import json
from unittest import TestCase
from unittest.mock import patch
from urllib.error import HTTPError

from scripts.operate import probe
from tests.scripts.abstraction import IScriptTest


class ProbeTests(IScriptTest, TestCase):
    """Exercise probe behavior.

    Attributes:
        None.

    Methods:
        response(data, urn='request') (Any): Return response for ProbeTests.
        setUp() (None): Prepare isolated fixtures for each test.
        test_health_access_boundary_and_authenticated_release() (None): Verify that health access boundary and authenticated release.
        test_monitor_rejects_inconsistent_response_or_public_release() (None): Verify that monitor rejects inconsistent response or public release.

    Example:
        None.
    """

    @staticmethod
    def response(data, urn="request"):
        """Return response for ProbeTests.

        Args:
            data (Any): Input data for this operation.
            urn (str): Stable resource or transaction identifier.

        Returns:
            Any: Stream returned to the caller.

        Raises:
            None.
        """
        body = {"status": "SUCCESS", "transactionUrn": urn, "data": data}
        stream = io.BytesIO(json.dumps(body).encode())
        stream.headers = {"X-Transaction-URN": "request"}
        return stream

    def setUp(self):
        """Prepare isolated fixtures for each test.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        self.enterContext(patch("scripts.operate.local_tls", return_value=None))
        self.open = self.enterContext(patch("scripts.operate.LOCAL.open"))

    def test_health_access_boundary_and_authenticated_release(self):
        """Verify that health access boundary and authenticated release.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        self.open.side_effect = [
            self.response({"status": "ok"}),
            HTTPError("local", 401, "unauthorized", {}, None),
            self.response({"role": "operator"}),
            self.response({"id": "verified"}),
        ]
        self.assertEqual(probe("read", "operate", fingerprint="device"), "verified")
        requests = [call.args[0] for call in self.open.call_args_list]
        self.assertEqual(len({r.get_header("X-reference-id") for r in requests}), 4)
        self.assertEqual([r.get_header("Authorization") for r in requests],
                         [None, None, "Bearer operate", "Bearer read"])
        self.assertTrue(all(r.get_header("X-device-fingerprint") == "device" for r in requests))

    def test_monitor_rejects_inconsistent_response_or_public_release(self):
        """Verify that monitor rejects inconsistent response or public release.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        missing = self.response({"status": "ok"}, None)
        missing.headers.clear()
        for expected, replies in (
            ("Invalid API response", [missing]),
            ("Invalid API response", [self.response({}, "other")]),
            ("Unexpected health", [self.response({"status": "failed"})]),
            ("Anonymous", [self.response({"status": "ok"}), self.response({"id": "public"})]),
        ):
            self.open.side_effect = replies
            with self.assertRaisesRegex(ValueError, expected):
                probe("read", "operate", fingerprint="device")
