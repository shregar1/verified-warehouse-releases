"""Test nested fastapi behavior.

Run these cases with python -m unittest tests.dependencies.test_nested_fastapi.

Class:
    NestedFastAPITests: Exercise nested fast API behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

from fastapi import Depends, Request

from app import Application
from constants.model import Model
from dependencies.model import ModelDependency
from dependencies.orchestrator import OrchestratorDependency
from dependencies.repository import RepositoryDependency
from dependencies.services import releases
from exceptions.app import ReleaseUnavailable
from models.product import Product
from scripts.client import ReferenceClient
from tests.dependencies.abstraction import IDependencyTest


class NestedFastAPITests(IDependencyTest, TestCase):
    """Exercise nested fast API behavior.

    Attributes:
        None.

    Methods:
        test_nested_yields_cache_and_cleanup_on_error() (None): Verify that nested yields cache and cleanup on error.

    Example:
        None.
    """

    def test_nested_yields_cache_and_cleanup_on_error(self):
        """Verify that nested yields cache and cleanup on error.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        path = Path(self.enterContext(TemporaryDirectory())) / "warehouse"
        app = Application(Mock(path=str(path)), "read")
        events = []
        model = type("CustomProduct", (Product,), {})
        repository = Depends(RepositoryDependency(Model.PRODUCT))

        async def select_model(request: Request):
            """Select model.

            Args:
                request (Request): Incoming request and its scoped state.

            Returns:
                Any: Model returned to the caller.

            Raises:
                None.
            """
            events.append(("model", request.headers["x-reference-id"]))
            return model

        async def service(request: Request, first=repository, second=repository):
            """Return service.

            Args:
                request (Request): Incoming request and its scoped state.
                first (Any): First.
                second (Any): Second.

            Returns:
                Iterator: Values yielded during service.

            Raises:
                None.
            """
            ref = request.headers["x-reference-id"]
            self.assertIs(first, second)
            self.assertIs(first.model, model)
            value = Mock()
            if ref == "failure":
                value.health.side_effect = ReleaseUnavailable()
            events.append(("open", ref))
            try:
                yield value
            finally:
                events.append(("close", ref))

        app.dependency_overrides[ModelDependency(Model.PRODUCT)] = select_model
        app.dependency_overrides[releases] = service
        with ReferenceClient(app) as client:
            for ref, status in (("success", 200), ("failure", 503)):
                response = client.get("/health", headers={"x-reference-id": ref})
                self.assertEqual(response.status_code, status)
            app.dependency_overrides[OrchestratorDependency("health")] = lambda: Mock(
                execute=lambda: {"status": "ok"}
            )
            self.assertEqual(client.get("/health").status_code, 200)
        self.assertEqual(
            events,
            [(event, ref) for ref in ("success", "failure") for event in ("model", "open", "close")],
        )
