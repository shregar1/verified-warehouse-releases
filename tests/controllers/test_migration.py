"""Check the entry point layout and isolation of Alpha application instances.

Run these cases with python -m unittest tests.controllers.test_migration.

Class:
    MigrationTests: Exercise migration behavior.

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

from app import Application
from scripts.client import ReferenceClient as TestClient
from tests.controllers.abstraction import IControllerTest


class MigrationTests(IControllerTest, TestCase):
    """Exercise migration behavior.

    Attributes:
        None.

    Methods:
        test_root_contains_only_application_entry_points() (None): Verify that root contains only application entry points.
        test_controller_registration_and_per_app_isolation() (None): Verify that controller registration and per app isolation.

    Example:
        None.
    """

    def test_root_contains_only_application_entry_points(self):
        """Verify that root contains only application entry points.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        root = Path(__file__).resolve().parents[2]
        self.assertEqual({p.name for p in root.glob("*.py")}, {"app.py", "main.py", "startup.py"})
        for tool in ("demo", "design_note"):
            self.assertTrue((root / "scripts" / f"{tool}.py").is_file())

    def test_controller_registration_and_per_app_isolation(self):
        """Verify that controller registration and per app isolation.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        with TemporaryDirectory() as root:
            apps = []
            for name in ("first", "second"):
                owner = Mock(path=str(Path(root) / name))
                owner.reader.return_value.release.id = name
                owner.reader.return_value.release.artifacts = {}
                apps.append(Application(owner, name))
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
