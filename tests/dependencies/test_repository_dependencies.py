"""Test repository dependencies behavior.

Run these cases with python -m unittest tests.dependencies.test_repository_dependencies.

Class:
    RepositoryDependencies: Provide a repository dependencies fixture for repository dependencies tests.

Method:
    None.

Var:
    None.

Example:
    None.
"""

import models
from concurrent.futures import ThreadPoolExecutor
from importlib import import_module
from inspect import isclass
from pathlib import Path
from pkgutil import walk_packages
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest import TestCase
from unittest.mock import Mock, patch

from abstractions.abstraction import request_id
from abstractions.dependency import in_request
from app import Application
from constants.model import Model
from constants.warehouse.product import PRODUCTS
from dependencies.model import ModelDependency
from dependencies.repository import RepositoryDependency
from factories.model import ModelFactory
from factories.repository import RepositoryFactory
from models.product import Product
from scripts.client import ReferenceClient as TestClient
from services.warehouse import Warehouse
from tests.dependencies.abstraction import IDependencyTest


class RepositoryDependencies(IDependencyTest, TestCase):
    """Provide a repository dependencies fixture for repository dependencies tests.

    Attributes:
        None.

    Methods:
        test_all_domain_models_have_dedicated_repositories() (None): Verify that all domain models have dedicated repositories.
        test_injected_models_reach_warehouse_and_api() (None): Verify that injected models reach warehouse and api.
        test_invalid_binding_rejected_before_opening_storage() (None): Verify that invalid binding rejected before opening storage.
        test_concurrent_requests_share_only_their_own_dependencies() (None): Verify that concurrent requests share only their own dependencies.
        test_refresh_factory_traces_and_worker_reuse() (None): Verify that refresh factory traces and worker reuse.

    Example:
        None.
    """

    def test_all_domain_models_have_dedicated_repositories(self):
        """Verify that all domain models have dedicated repositories.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        discovered = set()
        for module in walk_packages(models.__path__, models.__name__ + "."):
            for value in vars(import_module(module.name)).values():
                if isclass(value) and value.__module__ == module.name and value is not models.IModel:
                    discovered.add(value)
        self.assertEqual(discovered, set(ModelFactory.registry.values()))
        self.assertEqual(set(Model), set(ModelFactory.registry))
        self.assertEqual(set(Model), set(RepositoryFactory.registry))
        self.assertEqual(len(discovered), len(set(RepositoryFactory.registry.values())))

    def test_injected_models_reach_warehouse_and_api(self):
        """Verify that injected models reach warehouse and api.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        overrides = {
            key: type("Custom" + cls.__name__, (cls,), {}) for key, cls in ModelFactory.registry.items()
        }
        factory = RepositoryFactory(ModelFactory(overrides))
        root = Path(self.enterContext(TemporaryDirectory()))
        warehouse = Warehouse(root / "warehouse.db", 0.01, repository_factory=factory)
        self.addCleanup(warehouse.close)
        self.assertIsNot(warehouse.products, PRODUCTS)
        for name, product in warehouse.products.items():
            self.assertIs(type(product), overrides[Model.PRODUCT])
            self.assertEqual(product.contract, PRODUCTS[name].contract)
        candidate = warehouse.build(warehouse.active(), ())
        self.assertIs(type(candidate), overrides[Model.CANDIDATE])
        release = warehouse.publish(candidate)
        self.assertIs(type(release), overrides[Model.RELEASE])
        self.assertEqual(warehouse.active(), release)

        app = Application(warehouse, "reader-token")
        services = app.state.services
        self.assertIs(services.releases.product_repository, warehouse.product_repository)
        accounts = services.accounts.repository
        self.assertIs(type(accounts.principal(None, "reader")), overrides[Model.IDENTITY])
        stores = services.accounts.stores
        self.assertIs(type(stores.records.new_record()), overrides[Model.RECORD])
        seen = []

        def principal(repository, username, role):
            """Return principal.

            Args:
                repository (Any): Data access implementation for this operation.
                username (str): Account name used for lookup.
                role (str): Access level assigned to the principal.

            Returns:
                Any: Principal result.

            Raises:
                None.
            """
            seen.append(repository)
            return repository.model(username, role)

        with TestClient(app) as client, patch.object(type(accounts), "principal", principal):
            result = client.get("/products", headers={"Authorization": "Bearer reader-token"})
            self.assertEqual(result.status_code, 200)
            self.assertEqual(len(seen), 1)
            self.assertIsNot(seen[0], accounts)
            self.assertIs(seen[0].model, overrides[Model.IDENTITY])
            with patch.object(stores, "redis", Mock()) as redis:
                redis.eval.return_value = (1, 60)
                stores.charge("test", 5)
                redis.eval.assert_called_once()
        self.assertIs(RepositoryDependency(Model.PRODUCT).resolve().products, PRODUCTS)
        for key, default in ModelFactory.registry.items():
            self.assertIs(ModelFactory().get_class(key), default)

    def test_invalid_binding_rejected_before_opening_storage(self):
        """Verify that invalid binding rejected before opening storage.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        with self.assertRaises(TypeError):
            ModelFactory({Model.IDENTITY: ModelFactory.registry[Model.PRODUCT]})
        with self.assertRaises(KeyError):
            RepositoryDependency("missing").resolve()

    def test_concurrent_requests_share_only_their_own_dependencies(self):
        """Verify that concurrent requests share only their own dependencies.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        root = Path(self.enterContext(TemporaryDirectory()))
        warehouse = Warehouse(root / "warehouse.db", 0.01)
        self.addCleanup(warehouse.close)
        app = Application(warehouse, "read")
        service = app.state.services.releases
        barrier = Barrier(2)
        observed = {}

        def products():
            """Return products.

            Args:
                None.

            Returns:
                Any: Repo products returned to the caller.

            Raises:
                None.
            """
            repo = service.product_repository
            barrier.wait(timeout=10)
            observed[request_id.get()] = (repo, warehouse.product_repository)
            return repo.products

        app.dependency_overrides[ModelDependency(Model.PRODUCT)] = Mock(return_value=Product)
        with (
            TestClient(app) as client,
            patch.object(service, "products", products),
            ThreadPoolExecutor(2) as pool,
        ):
            responses = list(
                pool.map(
                    lambda _: client.get("/products", headers={"Authorization": "Bearer read"}), range(2)
                )
            )
        self.assertEqual([r.status_code for r in responses], [200, 200])
        self.assertEqual(set(observed), {r.headers["x-request-id"] for r in responses})
        self.assertEqual(len({id(repo) for repo, _ in observed.values()}), 2)
        for first, second in observed.values():
            self.assertIs(first, second)
        self.assertEqual(app.dependency_overrides[ModelDependency(Model.PRODUCT)].call_count, 2)
        self.assertFalse(in_request())

    def test_refresh_factory_traces_and_worker_reuse(self):
        """Verify that refresh factory traces and worker reuse.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        root = Path(self.enterContext(TemporaryDirectory()))
        warehouse = Warehouse(root / "warehouse.db", 0.01)
        self.addCleanup(warehouse.close)
        app = Application(warehouse, "read", "operate")
        seen = []
        original = warehouse._build_product

        def build(*args):
            """Build test repository dependencies.

            Args:
                args (tuple): Additional positional arguments.

            Returns:
                Any: Build result.

            Raises:
                None.
            """
            seen.append((request_id.get(), warehouse.candidates))
            return original(*args)

        with (
            TestClient(app) as client,
            patch.object(warehouse, "_build_product", build),
            patch("repositories.accounts.migrate") as migrate,
        ):
            with self.assertLogs(level="INFO") as logs:
                response = client.post(
                    "/refresh",
                    json={"products": ["monthly_commercial_summary"]},
                    headers={"Authorization": "Bearer operate"},
                )
            migrate.assert_not_called()
        self.assertEqual(response.status_code, 200)
        urn = response.headers["x-request-id"]
        self.assertEqual(len(seen), 4)
        self.assertEqual({rid for rid, _ in seen}, {urn})
        self.assertEqual(len({id(repo) for _, repo in seen}), 1)
        for stage in ("repository.get_instance", "model.get_class"):
            events = [r for r in logs.records if r.getMessage().startswith(f"stage={stage} ")]
            self.assertEqual({r.urn for r in events}, {urn})
            for key in ("identity", "product", "candidate", "release"):
                pair = [r.getMessage() for r in events if f"model={key}" in r.getMessage()]
                self.assertEqual(len(pair), 2, pair)
                self.assertIn("event=starting", pair[0])
                self.assertIn("outcome=ok event=completed", pair[1])
