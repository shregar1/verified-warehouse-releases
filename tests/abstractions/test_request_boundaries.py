"""Test request boundaries behavior.

Run these cases with python -m unittest tests.abstractions.test_request_boundaries.

Class:
    RequestBoundaryTests: Exercise request boundary behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

import ast
from pathlib import Path
from unittest import TestCase

from tests.abstractions.abstraction import IAbstractionTest


class RequestBoundaryTests(IAbstractionTest, TestCase):
    """Exercise request boundary behavior.

    Attributes:
        None.

    Methods:
        test_sql_and_repository_boundaries() (None): Verify that sql and repository boundaries.

    Example:
        None.
    """

    def test_sql_and_repository_boundaries(self):
        """Verify that sql and repository boundaries.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        root = Path(__file__).resolve().parents[2]
        for layer in (
            "controllers",
            "orchestrator",
            "middlewares",
            "services",
            "utilities",
            "scripts",
        ):
            for path in (root / layer).rglob("*.py"):
                with self.subTest(module=str(path.relative_to(root))):
                    for node in ast.walk(ast.parse(path.read_text())):
                        if isinstance(node, ast.ImportFrom):
                            module = (node.module or "").split(".")[0]
                            if layer in {"controllers", "orchestrator", "middlewares"}:
                                self.assertNotEqual(module, "repositories")
                            if layer == "services":
                                self.assertNotEqual(module, "orchestrator")
                        if isinstance(node, ast.Call) and isinstance(
                            node.func, ast.Attribute
                        ):
                            if node.func.attr == "execute" and layer == "controllers":
                                self.assertEqual(
                                    ast.unparse(node.func.value), "self.orchestrator"
                                )
                            else:
                                self.assertNotIn(
                                    node.func.attr,
                                    {
                                        "execute",
                                        "executemany",
                                        "executescript",
                                        "commit",
                                        "rollback",
                                    },
                                )
                        if layer == "middlewares" and isinstance(node, ast.Attribute):
                            self.assertNotEqual(node.attr, "repository")
