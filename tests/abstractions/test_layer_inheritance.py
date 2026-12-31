"""Test layer inheritance behavior.

Run these cases with python -m unittest tests.abstractions.test_layer_inheritance.

Class:
    LayerInheritanceTests: Exercise layer inheritance behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

import logging
from importlib import import_module
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from abstractions.abstraction import ILayer, request_id
from configurations.security import SecurityPolicy
from constants.model import Model
from decorators.access import RoutePolicy
from dependencies.model import ModelDependency
from exceptions.app import ApplicationError
from exceptions.http import ControllerError
from factories.model import ModelFactory
from factories.repository import RepositoryFactory
from middlewares.request.context import RequestContextMiddleware
from models.record import Record
from services.releases import ReleaseService
from tests.abstractions.abstraction import IAbstractionTest


class LayerInheritanceTests(IAbstractionTest, TestCase):
    """Exercise layer inheritance behavior.

    Attributes:
        None.

    Methods:
        test_concrete_layers_share_request_context() (None): Verify that concrete layers share request context.
        test_disabled_layer_logs() (None): Skip masked field construction while preserving request context.
        test_interfaces_are_exported_and_follow_parent_packages() (None): Verify that interfaces are exported and follow parent packages.
        test_request_urn_does_not_replace_storage_urn() (None): Verify that request urn does not replace storage urn.

    Example:
        None.
    """

    def test_disabled_layer_logs(self):
        """Skip masked field construction while preserving request context.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        self.addCleanup(logging.disable, logging.root.manager.disable)
        logging.disable(logging.INFO)
        with patch("abstractions.abstraction.log_fields") as fields:
            with ILayer.step(__name__, "read"):
                self.assertNotEqual(request_id.get(), "-")
            self.assertEqual(request_id.get(), "-")
            fields.assert_not_called()

    def test_concrete_layers_share_request_context(self):
        """Verify that concrete layers share request context.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        for name, classes in (
            ("Factory", (ModelFactory, RepositoryFactory)),
            ("Service", (ReleaseService,)),
            ("Exception", (ApplicationError, ControllerError)),
            ("Dependency", (ModelDependency,)),
            ("Decorator", (RoutePolicy,)),
            ("Model", ModelFactory.registry.values()),
            ("Repository", RepositoryFactory.registry.values()),
            ("Configuration", (SecurityPolicy,)),
            ("Middleware", (RequestContextMiddleware,)),
            ("Constant", (Model,)),
        ):
            with self.subTest(layer=name):
                layer = getattr(
                    import_module("abstractions." + name.lower()), name + "Layer"
                )
                self.assertTrue(issubclass(layer, ILayer))
                for concrete in classes:
                    interface = getattr(
                        import_module(concrete.__module__.split(".")[0]), "I" + name
                    )
                    self.assertTrue(issubclass(interface, layer))
                    self.assertTrue(issubclass(concrete, interface), concrete)

    def test_interfaces_are_exported_and_follow_parent_packages(self):
        """Verify that interfaces are exported and follow parent packages.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        root = Path(__file__).resolve().parents[2]
        for folder in root.iterdir():
            if not (folder / "__init__.py").is_file() or folder.name == "abstractions":
                continue
            for file in folder.rglob("__init__.py"):
                path = file.parent.relative_to(root)
                with self.subTest(package=str(path)):
                    package = import_module(".".join(path.parts))
                    module = import_module(package.__name__ + ".abstraction")
                    interfaces = [
                        obj
                        for obj in vars(module).values()
                        if isinstance(obj, type) and obj.__module__ == module.__name__
                    ]
                    self.assertTrue(interfaces)
                    for interface in interfaces:
                        self.assertIn(interface.__name__, package.__all__)
                        self.assertIs(getattr(package, interface.__name__), interface)
                        expected = (
                            ".".join(path.parts[:-1]) + ".abstraction"
                            if len(path.parts) > 1
                            else "abstractions." + interface.__name__[1:].lower()
                        )
                        self.assertTrue(
                            any(
                                base.__module__ == expected
                                for base in interface.__bases__
                            )
                        )

    def test_request_urn_does_not_replace_storage_urn(self):
        """Verify that request urn does not replace storage urn.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        row = Record()
        original = row.urn
        token = request_id.set("current-request")
        try:
            self.assertEqual(row.request_urn, "current-request")
            self.assertEqual(row.urn, original)
            self.assertEqual(Model.RECORD.request_urn, row.request_urn)
        finally:
            request_id.reset(token)
