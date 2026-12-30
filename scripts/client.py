"""Local simulation client with the same reference contract as Swagger.

Import ReferenceClient from scripts.client.

Class:
    ReferenceClient: Define reference client behavior for TestClient.

Method:
    None.

Var:
    None.

Example:
    >>> from scripts.client import ReferenceClient
    >>> from inspect import signature
    >>> 'request' in signature(ReferenceClient.send).parameters
    True
"""

from uuid import uuid4

from fastapi.testclient import TestClient

from dependencies.utility import UtilityDependency
from scripts.abstraction import IScript


class ReferenceClient(TestClient, IScript):
    """Define reference client behavior for TestClient.

    Attributes:
        None.

    Methods:
        send(request, **kwargs) (Any): Send reference client.

    Example:
        >>> from scripts.client import ReferenceClient
        >>> from inspect import signature
        >>> 'request' in signature(ReferenceClient.send).parameters
        True
    """

    def __init__(self, *args, **kwargs):
        """Initialize ReferenceClient with args, kwargs.

        Args:
            args (tuple): Additional positional arguments.
            kwargs (dict): Additional keyword arguments.

        Returns:
            None.

        Raises:
            None.
        """
        super().__init__(*args, **kwargs)
        self.headers.setdefault(
            "X-Device-Fingerprint", UtilityDependency("device_hmac").get().from_env().issue()
        )

    def send(self, request, **kwargs):
        """Send reference client.

        Args:
            request (Request): Incoming request and its scoped state.
            kwargs (dict): Additional keyword arguments.

        Returns:
            Any: Send result for ReferenceClient.

        Raises:
            None.
        """
        request.headers.setdefault("X-Reference-ID", uuid4().hex)
        return super().send(request, **kwargs)
