"""Local simulation client with the same reference contract as Swagger."""
from uuid import uuid4

from fastapi.testclient import TestClient


class ReferenceClient(TestClient):
    def send(self, request, **kwargs):
        request.headers.setdefault("X-Reference-ID", uuid4().hex)
        return super().send(request, **kwargs)
