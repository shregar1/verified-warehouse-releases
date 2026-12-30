from importlib import import_module
from inspect import isclass
from pathlib import Path
from pkgutil import walk_packages
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

import models
from application import create_app
from constants.model import Model
from constants.warehouse.product import PRODUCTS
from dependencies.repository import RepositoryDependency
from factories.model import ModelFactory
from factories.repository import RepositoryFactory
from orchestrator.warehouse import Warehouse


class RepositoryDependencies(TestCase):
    def test_all_domain_models_have_dedicated_repositories(self):
        discovered = set()
        for module in walk_packages(models.__path__, models.__name__ + "."):
            for value in vars(import_module(module.name)).values():
                if isclass(value) and value.__module__ == module.name:
                    discovered.add(value)
        self.assertEqual(discovered, set(ModelFactory.registry.values()))
        self.assertEqual(set(Model), set(ModelFactory.registry))
        self.assertEqual(set(Model), set(RepositoryFactory.registry))
        self.assertEqual(len(discovered), len(set(RepositoryFactory.registry.values())))

    def test_injected_models_reach_warehouse_and_api(self):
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

        app = create_app(warehouse, "reader-token")
        services = app.state.services
        self.assertIs(services.releases.product_repository, warehouse.product_repository)
        accounts = services.accounts.repository
        self.assertIs(type(accounts.principal(None, "reader")), overrides[Model.IDENTITY])
        stores = services.accounts.stores
        self.assertIs(type(stores.records.new_record()), overrides[Model.RECORD])
        with (
            TestClient(app) as client,
            patch.object(accounts, "principal", wraps=accounts.principal) as principal,
        ):
            result = client.get("/products", headers={"Authorization": "Bearer reader-token"})
            self.assertEqual(result.status_code, 200)
            principal.assert_called_once_with(None, "reader")
            with patch.object(stores, "redis", Mock()) as redis:
                redis.eval.return_value = (1, 60)
                stores.charge("test", 5)
                redis.eval.assert_called_once()
        self.assertIs(RepositoryDependency(Model.PRODUCT).resolve().products, PRODUCTS)
        for key, default in ModelFactory.registry.items():
            self.assertIs(ModelFactory().get_class(key), default)

    def test_invalid_binding_rejected_before_opening_storage(self):
        with self.assertRaises(TypeError):
            ModelFactory({Model.IDENTITY: ModelFactory.registry[Model.PRODUCT]})
        with self.assertRaises(KeyError):
            RepositoryDependency("missing").resolve()
