from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

from fastapi import Request
from fastapi.testclient import TestClient

from abstractions.abstraction import ILayer
from application import create_app
from dependencies.services import releases
from dtos.middleware.request_context import PostRequestContext, PreRequestContext
from utilities.hmac import DeviceHMAC
from utilities.log_identity import log_identity


class SignedContextTests(TestCase):
    def setUp(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.device = DeviceHMAC.from_env().issue()
        self.headers = {"X-Reference-ID": "integration", "X-Device-Fingerprint": self.device}
        self.app = create_app(Mock(path=str(folder / "warehouse")), "reader", "operator")

    def test_rejection_precedes_authentication(self):
        forged = self.device[:-1] + ("a" if self.device[-1] != "a" else "b")
        with TestClient(self.app) as client:
            for value in (None, "random", forged, log_identity("device_fingerprint", self.device)):
                headers = {"X-Reference-ID": "test"}
                if value:
                    headers["X-Device-Fingerprint"] = value
                response = client.get("/private", headers=headers)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.headers["x-reference-id"], "test")
                if value:
                    self.assertNotIn(value, response.text)
            duplicate = client.get(
                "/private", headers=[*self.headers.items(), ("X-Device-Fingerprint", self.device)]
            )
            self.assertEqual(duplicate.status_code, 400)
            self.assertEqual(client.get("/private", headers=self.headers).status_code, 401)

    def test_authenticated_context(self):
        captured = []

        def inspect(request: Request):
            captured.append((request.state.pre_context, request.state.post_context, ILayer().request_context))
            return self.app.state.services.releases

        self.app.dependency_overrides[releases] = inspect
        with TestClient(self.app, headers=self.headers) as client:
            credentials = {"username": "operator.test", "password": "temporary sample password"}
            created = client.post(
                "/auth/users",
                json={**credentials, "role": "operator"},
                headers={"Authorization": "Bearer operator"},
            )
            self.assertEqual(created.status_code, 201)
            token = client.post("/auth/login", json=credentials).json()["data"]["access_token"]
            response = client.get(
                "/products", headers={"Authorization": "Bearer " + token, "Idempotency-Key": "my-retry"}
            )
        self.assertIsNone(ILayer().request_context)
        self.assertEqual(response.status_code, 200, response.text)
        ((pre, post, current),) = captured
        self.assertIs(type(pre), PreRequestContext)
        self.assertIs(type(post), PostRequestContext)
        self.assertEqual(post, current)
        self.assertEqual(post.request_id, response.headers["x-transaction-urn"])
        self.assertEqual(post.reference_id, "integration")
        self.assertEqual(post.idempotency_key, log_identity("idempotency_key", "my-retry"))
        self.assertEqual(
            post.device_fingerprint, log_identity("device_fingerprint", self.device.split(".")[1])
        )
        self.assertNotIn(self.device, post.model_dump_json())
        self.assertTrue(post.user_urn)
        self.assertTrue(post.user_id)
        self.assertEqual(post.user_type_id, 2)
