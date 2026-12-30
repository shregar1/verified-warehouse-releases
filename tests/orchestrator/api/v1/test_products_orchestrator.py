"""Test products orchestrator behavior.

Run these cases with python -m unittest tests.orchestrator.api.v1.test_products_orchestrator.

Class:
    ProductsOrchestratorTests: Exercise products orchestrator behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from unittest import TestCase
from unittest.mock import Mock

from models.product import Product
from orchestrator.api.v1.releases import ProductsOrchestrator
from tests.orchestrator.api.v1.abstraction import IV1OrchestratorTest


class ProductsOrchestratorTests(IV1OrchestratorTest, TestCase):
    """Exercise products orchestrator behavior.

    Attributes:
        None.

    Methods:
        test_hides_queries_and_contract() (None): Verify that hides queries and contract.

    Example:
        None.
    """

    def test_hides_queries_and_contract(self):
        """Verify that hides queries and contract.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        service = Mock()
        service.products.return_value = {
            "monthly": Product("Reports", ("daily",), ("month",), "private", "internal")
        }
        item = ProductsOrchestrator(service).execute()["monthly"]
        self.assertEqual(
            item.model_dump(),
            {"owner": "Reports", "dependencies": ["daily"], "grain": ["month"]},
        )
