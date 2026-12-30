import ast
from pathlib import Path
from unittest import TestCase

from tests.abstractions.abstraction import IAbstractionTest


class RequestBoundaryTests(IAbstractionTest, TestCase):
    def test_sql_and_repository_boundaries(self):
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
