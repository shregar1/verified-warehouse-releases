"""Test extended security behavior.

Run these cases with python -m unittest tests.services.test_extended_security.

Class:
    ExtendedTests: Exercise extended behavior.

Method:
    b64(raw) (Any): Return b64.

Var:
    None.

Example:
    None.
"""

import base64
import json
import jwt
import os
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives import serialization as ser
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from loguru import logger

from abstractions.abstraction import configure_layer_logging, request_id
from app import Application
from configurations.transport import tls_options
from scripts.client import ReferenceClient as TestClient
from tests.services.abstraction import IServiceTest
from utilities.privacy import sanitize


def b64(raw):
    """Return b64.

    Args:
        raw (Any): Raw.

    Returns:
        Any: B64 result.

    Raises:
        None.
    """
    return base64.b64encode(raw).decode()


class ExtendedTests(IServiceTest, unittest.TestCase):
    """Exercise extended behavior.

    Attributes:
        None.

    Methods:
        setUp() (None): Prepare isolated fixtures for each test.
        client(**settings) (Any): Return client for ExtendedTests.
        test_signed_identity_requires_claims_and_persistent_logout() (None): Verify that signed identity requires claims and persistent logout.
        test_lattice_envelope_and_required_mode() (None): Verify that lattice envelope and required mode.
        test_store_limits_blocks_and_unavailability() (None): Verify that store limits blocks and unavailability.
        test_tls_and_privacy() (None): Verify that tls and privacy.
        test_inherited_loguru_urn_and_nested_completion() (None): Verify that inherited loguru urn and nested completion.

    Example:
        None.
    """

    def setUp(self):
        """Prepare isolated fixtures for each test.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.owner = Mock(path=str(self.root / "warehouse"))
        self.admin = {"Authorization": "Bearer admin"}

    def client(self, **settings):
        """Return client for ExtendedTests.

        Args:
            settings (dict): Runtime configuration for this component.

        Returns:
            Any: Client result for ExtendedTests.

        Raises:
            None.
        """
        with patch.dict(os.environ, settings):
            app = Application(self.owner, "reader", "admin")
        return self.enterContext(TestClient(app, client=("127.0.0.1", 9999)))

    def test_signed_identity_requires_claims_and_persistent_logout(self):
        """Verify that signed identity requires claims and persistent logout.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        path = self.root / "public.pem"
        path.write_bytes(
            key.public_key().public_bytes(ser.Encoding.PEM, ser.PublicFormat.SubjectPublicKeyInfo)
        )
        env = dict(
            WAREHOUSE_JWT_ISSUER="local-test",
            WAREHOUSE_JWT_AUDIENCE="alpha",
            WAREHOUSE_JWT_PUBLIC_KEY=str(path),
        )
        c = self.client(**env)
        now = int(time.time())

        def headers(**changes):
            """Return headers.

            Args:
                changes (dict): Changes.

            Returns:
                dict: Headers result.

            Raises:
                None.
            """
            claims = dict(
                iss="local-test",
                aud="alpha",
                sub="tester",
                jti="one",
                iat=now,
                exp=now + 300,
                token_use="access",
                role="operator",
            )
            return {"Authorization": "Bearer " + jwt.encode({**claims, **changes}, key, algorithm="RS256")}

        h = headers()
        self.assertEqual(c.get("/auth/me", headers=h).json()["data"], {"username": "tester", "role": "reader"})
        self.assertEqual(c.post("/refresh", headers=h, json={}).status_code, 403)
        for change in [dict(aud="other"), dict(iss="other"), dict(token_use="refresh"), dict(exp=now - 10)]:
            self.assertEqual(c.get("/auth/me", headers=headers(**change)).status_code, 401)
        self.assertEqual(c.post("/auth/logout", headers=h).status_code, 200)
        self.assertEqual(self.client(**env).get("/auth/me", headers=h).status_code, 401)

    def test_lattice_envelope_and_required_mode(self):
        """Verify that lattice envelope and required mode.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        key = ec.generate_private_key(ec.SECP256R1())
        path = self.root / "key.pem"
        path.write_bytes(key.private_bytes(ser.Encoding.PEM, ser.PrivateFormat.PKCS8, ser.NoEncryption()))
        c = self.client(WAREHOUSE_ECDH_KEY=str(path))
        peer = ec.generate_private_key(ec.SECP256R1())
        shared = peer.exchange(ec.ECDH(), key.public_key())
        secret = HKDF(hashes.SHA256(), 32, b"lattice-ecdh-salt", b"lattice-ecdh").derive(shared)
        iv = os.urandom(12)
        user = dict(username="tester", password="only-for-local-testing")
        envelope = dict(
            encrypted=True,
            algorithm="AES-GCM",
            iv=b64(iv),
            client_public_key=b64(
                peer.public_key().public_bytes(ser.Encoding.DER, ser.PublicFormat.SubjectPublicKeyInfo)
            ),
            payload=b64(AESGCM(secret).encrypt(iv, json.dumps(user).encode(), None)),
        )
        for body in [user, {**envelope, "payload": "invalid"}]:
            self.assertEqual(c.post("/auth/users", headers=self.admin, json=body).status_code, 400)
        self.assertEqual(c.post("/auth/users", headers=self.admin, json=envelope).status_code, 201)

    def test_store_limits_blocks_and_unavailability(self):
        """Verify that store limits blocks and unavailability.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        c = self.client()
        stores = c.app.state.services.accounts.stores
        stores.redis = Mock()
        stores.redis.eval.return_value = (361, 24)
        self.assertEqual(c.get("/products", headers=self.admin).status_code, 429)
        stores.redis.eval.return_value = (1, 60)
        stores.mongo = Mock()
        stores.blocks = Mock()
        stores.blocks.find.return_value.limit.return_value = [{"type": "ip", "value": "127.0.0.0/8"}]
        self.assertEqual(c.get("/products", headers=self.admin).status_code, 403)
        stores.blocks.find.side_effect = RuntimeError("internal")
        self.assertEqual(c.get("/products", headers=self.admin).status_code, 503)
        stores.audit_dsn = "example"
        with patch("psycopg.connect", side_effect=RuntimeError("private")):
            result = c.post("/refresh", headers=self.admin, json={})
        self.assertEqual(result.status_code, 503)
        self.assertNotIn("private", result.text)
        self.owner.prune.assert_not_called()

    def test_tls_and_privacy(self):
        """Verify that tls and privacy.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(tls_options("127.0.0.1"), {})
            with self.assertRaises(ValueError):
                tls_options("0.0.0.0")
        self.assertEqual(
            sanitize({"sample": [["123-45-6789", {"password": "hidden"}]]}, "product"),
            {"sample": [["[REDACTED]", {}]]},
        )

    def test_inherited_loguru_urn_and_nested_completion(self):
        """Verify that inherited loguru urn and nested completion.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        configure_layer_logging()
        events = []
        sink = logger.add(lambda msg: events.append(msg.record), diagnose=False)
        self.addCleanup(logger.remove, sink)
        c = self.client()
        with ThreadPoolExecutor(2) as workers:
            results = list(workers.map(lambda _: c.get("/products", headers=self.admin), range(2)))
        self.assertEqual(len({r.headers["x-transaction-urn"] for r in results}), 2)
        for r in results:
            urn = r.headers["x-request-id"]
            self.assertEqual(urn, r.headers["x-transaction-urn"])
            for step, parent in (
                ("orchestrator.products", "controller.products"),
                ("releases.products", "orchestrator.products"),
            ):
                pair = [
                    e
                    for e in events
                    if e["extra"]["urn"] == urn and e["message"].startswith(f"stage={step} ")
                ]
                self.assertEqual([e["extra"]["parent"] for e in pair], [parent] * 2)
                self.assertIn("event=starting", pair[0]["message"])
                self.assertIn("event=completed", pair[1]["message"])
        self.assertEqual(request_id.get(), "-")
