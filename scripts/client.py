"""Local simulation client with the same reference contract as Swagger."""
from uuid import uuid4

from fastapi.testclient import TestClient

from scripts.abstraction import IScript
from utilities.hmac import DeviceHMAC


class ReferenceClient(TestClient, IScript):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.headers.setdefault("X-Device-Fingerprint", DeviceHMAC.from_env().issue())

    def send(self, request, **kwargs):
        request.headers.setdefault("X-Reference-ID", uuid4().hex)
        return super().send(request, **kwargs)
