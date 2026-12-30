"""Compatibility checks covering the pre-migration public entry points."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

import accounts
import products
import server
import warehouse
from application import create_app
from constants.warehouse.product import PRODUCTS
from orchestrator.warehouse import Warehouse
from scripts.client import ReferenceClient as TestClient
from services.accounts import Accounts


class MigrationTests(TestCase):
    def test_legacy_imports_use_the_same_implementations(self):
        self.assertIs(server.create_app, create_app)
        self.assertIs(warehouse.Warehouse, Warehouse)
        self.assertIs(products.PRODUCTS, PRODUCTS)
        self.assertIs(accounts.Accounts, Accounts)

    def test_controller_registration_and_per_app_isolation(self):
        with TemporaryDirectory() as root:
            apps = []
            for name in ("first", "second"):
                owner = Mock(path=str(Path(root) / name))
                owner.reader.return_value.release.id = name
                owner.reader.return_value.release.artifacts = {}
                apps.append(create_app(owner, name))
            expected = {
                "GET": {"/health", "/auth/me", "/release", "/products", "/products/{name}"},
                "POST": {"/auth/login", "/auth/logout", "/auth/users", "/refresh"},
                "DELETE": {"/auth/users/{username}"},
            }
            for app, token in zip(apps, ("first", "second")):
                schema = app.openapi()["paths"]
                self.assertEqual(
                    {(verb.upper(), path) for path in schema for verb in schema[path]},
                    {(verb, path) for verb, paths in expected.items() for path in paths},
                )
                with TestClient(app) as client:
                    response = client.get("/release", headers={"Authorization": "Bearer " + token})
                    self.assertEqual(response.json()["data"]["id"], token)
                    self.assertEqual(client.get("/release").status_code, 401)
